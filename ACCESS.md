# Atenos agent: access (settled with the user in Phase 0, 2026-11-28)

Never write secret values here or anywhere. Names and where they live only.

| Service | How reached | Env var / login | Verified | Date |
|---|---|---|---|---|
| OpenRouter (AI calls in our code) | `https://openrouter.ai/api/v1/chat/completions`, key loaded from root `.env` | `OPENROUTER_API_KEY` | yes: real call to `anthropic/claude-haiku-5.5` returned 200. Key limit $30, shared with the viran agent. | 2026-11-28 |
| Hub (prompthack.aaltoes.com) | `prompthack` MCP (`get_my_team`, `get_my_project`) | user's hub login | yes: team milk has `atenos` and `viran` picked. Only the user presses Submit. | 2026-11-28 |
| Discord (Prompt Strategy Hackathon server) | Claude in Chrome, own new tab, read only | user signed in to discord.com in Chrome | yes: read #announcements, #questions, #atenos. Never post. If the Chrome extension is busy (another agent uses it), use the built-in browser; the user may need to sign in there. | 2026-11-28 |
| Claude in Chrome | `mcp__claude-in-chrome__*`, always own new tab, close it after | user's Chrome | yes (connected, Browser 1) | 2026-11-28 |
| Built-in browser | `mcp__Claude_Browser__*` | none | available (opens on demand) | 2026-11-28 |
| Web search | `WebSearch` tool; `agent-reach` (web via Jina Reader, YouTube via yt-dlp, RSS) | none | yes (WebSearch call ok; `agent-reach doctor`: web/youtube/rss ok, reddit/x off) | 2026-11-28 |
| GitHub | `gh` CLI, account `tranminhkhoivas-jpg` | keyring login | yes (`gh api user` ok). User allowed a public repo for the entry ("do whatever"); not created yet. | 2026-11-28 |
| Local tools | Python 3.11.9 (pandas 3.1.1, requests), Node 24.11, uv 0.11 | none | yes; all 31 Vireon CSVs load with Python csv | 2026-11-28 |

## Skipped
- Maritime bonus: skipped (needs the user's card, not needed for the Atenos entry).
- Reddit / X backends in agent-reach: not installed; not needed.

## Open
- Questions to Atenos (judging criteria; demo-env events after 2026-11-23; live tool vs briefing pack): not visible in #questions or #atenos on 2026-11-28 at check time. Read Discord again for answers or posts by Atenos; do not post.
