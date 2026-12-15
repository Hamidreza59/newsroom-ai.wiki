# Architecture

newsroom-ai produces **Bits & Bulls**, a daily animated markets, AI, tech and biotech news show, and publishes it to [aeqora.ai](https://aeqora.ai) and YouTube. This page describes how the production system on AWS is put together. Diagram sources live in [`docs/architecture/render.py`](https://github.com/Hamidreza59/newsroom-ai/tree/main/docs/architecture) (hand-laid SVG, exported to PNG).

## Purpose

- Run a fully automated, low-cost newsroom: a LangGraph agent team writes the show, AWS services voice and render it, and the result is published to the website and uploaded **privately** to YouTube for human review.
- Keep the public site cheap and safe: one small Graviton instance behind a Cloudflare Tunnel with no inbound ports, and a serverless, pay-per-run pipeline for the heavy work.

## System overview

[![System overview](system-overview.png)](https://raw.githubusercontent.com/wiki/Hamidreza59/newsroom-ai/system-overview.svg)

*Click to open full size (SVG) · [PNG](https://raw.githubusercontent.com/wiki/Hamidreza59/newsroom-ai/system-overview.png)*

[SVG](system-overview.svg)

Connectors are colour-coded: user traffic (blue), daily pipeline (orange), CI/CD and admin (purple), data and secrets (green dashed), external calls (grey dotted). Numbered badges refer to the steps below and to the Flow key in the diagram: 1-4 and 15 website, 5-9 daily pipeline, 10-14 CI/CD.

### Components

| Component | Tech | Where it runs | Responsibility |
|---|---|---|---|
| web | Next.js, port 3000 | EC2 host, Docker Compose | Public website (SSR); calls `api` over the internal network |
| api | FastAPI, port 8000 | EC2 host, Docker Compose | Site and content API; reads published content from `/srv/newsroom/out`; calls `mcp` for live market and news data |
| mcp (site) | FastMCP, streamable-http, port 8765 | EC2 host, Docker Compose | MCP server for live data; has its own `mcp-data` volume, separate from the pipeline database |
| cloudflared | Cloudflare Tunnel connector | EC2 host, Docker Compose | Outbound-only tunnel to Cloudflare; the only path in |
| S3 sync timer | systemd timer | EC2 host | Every 10 minutes: `aws s3 sync s3://<bucket>/out` to `/srv/newsroom/out` |
| agents | Python, LangGraph, MCP over stdio, RAG over SQLite | ECS Fargate (1 vCPU / 2 GB) | Writes the episode package and script (see below) |
| voice | Python, Amazon Polly (generative; Ruth, Matthew, Stephen) | ECS Fargate (1 vCPU / 2 GB) | Per-anchor speech, per-sentence captions, lip-sync tracks, intro sting, 5-minute runtime cap |
| studio | Remotion (Node) | ECS Fargate (4 vCPU / 8 GB, 30 GB disk) | Renders the show open, desk, Theo's studio, the vertical Short and the thumbnail |
| publisher | Python | ECS Fargate (0.5 vCPU / 1 GB) | Builds the website post and feed and writes them to S3 `out/` |
| youtube | Python, YouTube Data API | ECS Fargate (0.5 vCPU / 1 GB) | Uploads the video as private, then sets thumbnail, captions and playlists |
| Scheduler + Step Functions | EventBridge Scheduler, Standard state machine `newsroom-daily` | AWS (serverless) | Weekday trigger and orchestration of the five tasks |
| Amazon Bedrock | Claude Haiku 4.5 (smart tier), Qwen3 VL (fast tier) | AWS | LLM calls from the agents task |
| S3 content bucket | Private, versioned, SSE-S3, TLS only | AWS | Published content, episode handoff, state database, deploy files |
| ECR | 8 repositories | AWS | Images: `web`, `api`, `mcp` (keep 10) and `agents`, `voice`, `studio`, `publisher`, `youtube` (keep 2) |
| SSM Parameter Store | SecureString | AWS | Tunnel token (`/newsroom/env`) and YouTube OAuth secrets (`/newsroom/youtube/*`) |
| SNS | Email topic `newsroom-pipeline` | AWS | Success and failure notices to hello@aeqora.ai |
| CloudWatch Logs | 14-day retention | AWS | One log group per pipeline task |
| AWS Budgets | $25 monthly budget | AWS | Email at 80% actual ($20) and 100% forecast |
| Cloudflare | Free plan | Edge | DNS for aeqora.ai, TLS, CDN, Tunnel |
| Zoho Mail | MX records in Cloudflare DNS | External | Mailbox for hello@aeqora.ai |

AWS region is `us-east-1`. The VPC has one AZ and one public subnet, with no NAT gateway. The EC2 instance has no inbound security-group rules. Fargate tasks get a public IP for outbound access and have no inbound rules either.

## Daily pipeline

[![Daily pipeline](daily-pipeline.png)](https://raw.githubusercontent.com/wiki/Hamidreza59/newsroom-ai/daily-pipeline.svg)

*Click to open full size (SVG) · [PNG](https://raw.githubusercontent.com/wiki/Hamidreza59/newsroom-ai/daily-pipeline.png)*

[SVG](daily-pipeline.svg)

EventBridge Scheduler fires `cron(30 17 ? * MON-FRI)` in `America/New_York`. The numbers match the badges in the diagram.

1. **Schedule.** The scheduler starts the `newsroom-daily` state machine (Standard, 2-hour timeout). It sets the episode date from the execution start time (or uses a supplied `date`).
2. **Spot first, retry on-demand.** Each step runs as a Fargate task on Spot; on any error the same step is retried once on on-demand Fargate. A second failure publishes to SNS and fails the execution.
3. **agents task (1 vCPU / 2 GB).** Starts fresh for the date, restores `state/newsroom.db`, then runs the LangGraph. News (RSS, Hacker News) and quotes (Yahoo) arrive through the MCP server over stdio. A market snapshot feeds three parallel desks (finance, AI, biotech) and the market analyst; the assignment editor balances the rundown; the scriptwriter and Theo's deep dive follow; hook, explainer and quiz segments are added; the editor applies guardrails (grounding, time budget, medical-claims and political filters) and can send the script back for revision at most twice; the package then passes the review gate. All LLM calls go to Bedrock. The package and the new state database are pushed to S3.
4. **voice task (1 vCPU / 2 GB).** Pulls `episodes/<date>/`, synthesises speech with Polly, builds captions, lip-sync tracks and the intro sting, and measures real audio against the 5-minute cap (dropping the lowest-ranked story if needed).
5. **studio task (4 vCPU / 8 GB, 30 GB disk).** Renders the show, the vertical Short and the thumbnail with Remotion.
6. **publisher task (0.5 vCPU / 1 GB).** Builds the website post and feed and writes them to S3 `out/`; the live site picks them up within 10 minutes.
7. **youtube task (0.5 vCPU / 1 GB).** Uploads the video as **private**, then sets thumbnail, captions and playlists. OAuth secrets come from SSM.
8. **Notify.** SNS emails hello@aeqora.ai on success, or on failure with the failed step, the error and an execution link.

Steps hand files to each other only through S3 `episodes/<date>/`; the `newsroom-step` wrapper pulls before and pushes after each command, and still pushes if the command fails.

## Website request path

Badges 1-4 and 15 in the system overview.

1. A visitor requests `aeqora.ai`. Cloudflare terminates TLS and serves cached static assets (`/_next/static/` is cached for a month).
2. Cloudflare forwards the request through the Tunnel to the `cloudflared` container on the instance; no inbound port is open.
3. `cloudflared` routes `aeqora.ai` to `web:3000` and `api.aeqora.ai` to `api:8000` on the internal Docker network.
4. `web` renders pages server-side from `api`. `api` serves episodes and features from `/srv/newsroom/out` (synced from S3 every 10 minutes) and calls `mcp` for live market and news data.
5. Episode media is served by `api` from the same synced directory.

## CI/CD

[![CI/CD](ci-cd.png)](https://raw.githubusercontent.com/wiki/Hamidreza59/newsroom-ai/ci-cd.svg)

*Click to open full size (SVG) · [PNG](https://raw.githubusercontent.com/wiki/Hamidreza59/newsroom-ai/ci-cd.png)*

[SVG](ci-cd.svg)

Numbered steps match the badges in the diagram.

1. The maintainer pushes a feature branch and opens a pull request.
2. **Pull request checks** run, path-filtered:

- `python`: pytest and ruff
- `web`: typecheck, build, and a check that the image and favicon assets are served
- `studio`: typecheck
- `infra`: tests, typecheck and `cdk synth`
- `pipeline-images`: builds the pipeline and MCP images for arm64 without pushing

3. Merge to `main` once checks are green. The `deploy` workflow runs on arm64 runners; a `changes` job diffs the push and sets flags per service:

- If the site changed (web, api, mcp, shared packages, `deploy/`): build and push `web`, `api`, `mcp` to ECR tagged with the commit SHA and `latest`, upload `compose.prod.yml` to `s3://<bucket>/deploy/`, then run `AWS-RunShellScript` through SSM Run Command to write the new image tag and restart `newsroom-compose` on the instance.
- If a pipeline service changed (agents, voice, studio, publisher, youtube): build and push that image. The Fargate task definitions reference `latest`, so the next daily run uses it with no further deploy step.

Steps 4 to 10 in the diagram: (4) the workflow diffs the push and builds images; (5) it assumes the deploy role through GitHub OIDC, so there are no long-lived AWS keys in GitHub; (6) the role pushes to ECR, writes `deploy/*` in S3 and can run one SSM document on one instance; (7) the host pulls images and fetches the compose file; (8) Run Command writes the new image tag and restarts `newsroom-compose`; (9) pipeline tasks pick up `:latest` at the next run; (10) infrastructure changes are applied by the maintainer with `cdk deploy` from AWS CloudShell.

| What | Deploys automatically on merge | Needs manual `cdk deploy` from CloudShell |
|---|---|---|
| Site images (web, api, mcp) and compose file | Yes | No |
| Pipeline images | Yes (picked up at next run) | No |
| CDK stacks (`NewsroomLaunchStack`, `NewsroomPipelineStack`): VPC, EC2, S3, ECR, IAM, Step Functions, Scheduler, SNS, Budgets, task definitions | No (CI only runs tests, typecheck and `cdk synth`) | Yes |
| Cloudflare, Zoho and SSM secrets | No | Manual (console or CLI) |

## Data and storage

| Location | Contents | Retention |
|---|---|---|
| S3 `out/` | Published site content: dated post folders and `web/` feed | Kept; old versions expire after 30 days |
| S3 `episodes/<date>/` | Per-run handoff: package, script, audio, captions, video, thumbnail, YouTube result | Expires after 14 days |
| S3 `state/newsroom.db` | Agents' SQLite store: coverage history, vector index for the news archive and style guide, segment log, quiz memory | Kept (versioned) |
| S3 `deploy/` | `compose.prod.yml` uploaded by CI | Kept (versioned) |
| S3 `demo/` | Output of demo-mode runs only | Kept |
| EC2 volumes | `/srv/newsroom/out` (synced copy), `api-data`, `mcp-data` | Rebuilt from S3 or recreated; 20 GB encrypted gp3 |
| CloudWatch Logs | One group per pipeline task | 14 days |
| ECR | Images | Last 10 (site) or last 2 (pipeline) |

The bucket is private, versioned, SSE-S3 encrypted, TLS-only and retained on stack deletion. Non-current versions expire after 30 days.

## Security

- **No inbound ports.** The EC2 security group has no inbound rules. Visitors reach the site only through the Cloudflare Tunnel, which the instance initiates outbound. Admin access is SSM Session Manager.
- **OIDC with an immutable subject.** The deploy role trusts only the GitHub OIDC provider with audience `sts.amazonaws.com` and the exact subject for this repository and `main` branch. The subject uses GitHub's immutable owner and repository IDs, so a renamed or recreated repo cannot assume it. Sessions last one hour.
- **Least-privilege roles.** Each Fargate task has its own role. All tasks get S3 access only on the prefixes they use; agents add Bedrock invoke (and `state/`); voice adds `polly:SynthesizeSpeech`; publisher adds `out/`; only the youtube task can read the SSM secrets. The instance role can pull the three site images, read S3 and read `/newsroom/*` parameters. The deploy role can push images, write `deploy/*`, and run one SSM document on one instance.
- **Secrets in SSM SecureStrings.** The Tunnel token and YouTube OAuth credentials are not in the repository, images or task definitions in plain text; ECS injects the YouTube secrets at start.
- **Hardening.** IMDSv2 required, encrypted volumes, image scan on push, default security group locked down, and the deploy workflow skips AWS steps unless the role variable is set.
- **No keys in the repo.** No AWS access keys or API tokens are committed.

## Cost

Measured monthly figures (USD):

| Item | Cost |
|---|---|
| Site: t4g.micro, 20 GB gp3, public IPv4 | about 11 to 12 |
| Pipeline compute (Fargate Spot, mostly the studio render) | about 1 to 2 |
| Bedrock (Haiku 4.5 and Qwen3 VL) | about 0.7 |
| Polly (generative) | about 0 in the first year (free tier), then about 3 |
| ECR, S3 and CloudWatch Logs | about 1 |
| Cloudflare (free plan, Tunnel) | 0 |

The AWS Budget is **$25 per month**, with email alerts at 80% actual ($20) and 100% forecast.

## Editorial guardrails

- **Grounding.** The editor rejects numbers that do not match the market data and names that are not in the source material; the LLM call budget and a circuit breaker bound each run, with deterministic fallbacks if a model fails.
- **Political filter.** Partisan-politics vocabulary (for example senators, elections, campaign finance) is detected and blocked; neutral regulatory facts such as SEC, FDA, Fed and tariffs pass.
- **Medical claims.** The biotech desk has its own medical-claims guardrail.
- **Review before public.** YouTube uploads are **private** by default. If guardrails had to rewrite on-air copy, the package is flagged `needs_review` and the uploader forces private even if a more open setting was requested.
- **AI disclosure.** The description states that the hosts are AI-generated characters and that the show is produced with AI tools, and the YouTube altered/synthetic content setting is used where available.

## Known limitations and roadmap

- **Market data licence.** Quotes come from Yahoo's unofficial chart API, which is not licensed for commercial use. Swap `data/market.py` for a licensed provider before monetising.
- **Model access.** The smart tier is Claude Haiku 4.5; access to a newer Haiku (5.5) is pending and the model is a CDK context value, so moving is a configuration change.
- **Embeddings.** The RAG store currently uses an offline hashing embedder by default (Ollama is optional locally). Hosted embeddings, such as Titan on Bedrock, are not yet wired in.
- **Two separate databases.** The always-on site MCP server keeps its own data volume on the instance, separate from the pipeline's `state/newsroom.db` in S3, so the site's search and archive do not yet see the pipeline's memory.
- **Single instance.** The site runs on one t4g.micro in one AZ; an instance failure means downtime until it is replaced (cheap by design).
- **Manual infrastructure deploys.** CDK changes are applied from CloudShell, not CI.
- **Human approval in the cloud.** The LangGraph review gate currently only flags a package; routing the approval through SNS or Slack, durable checkpoints, and a viewer-question segment are open items.

## Regenerating the diagrams

The diagrams are produced by `render.py` in this wiki. Requires `rsvg-convert` (`brew install librsvg`):

```bash
uv run --native-tls --with diagrams python render.py --repo ~/llm/newsroom-ai
```
