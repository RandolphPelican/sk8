# SK8 API v2 — Endpoints

Auth: `Authorization: Bearer <token>` on everything except register/login/config/health and the web pages.

`target_letters` is always 3 (SK8) or 5 (SKATE); anything else is refused with 422.
`GET /api/v1/health` answers 503 when the database is unreachable.

## Auth
| Method | Path | What |
|---|---|---|
| POST | /api/v1/auth/register | `{username, email, password, stance, accept_terms: true}` → token. Username 3–20 characters. |
| POST | /api/v1/auth/login | `{username, password}` → token. Capitals in the username don't matter. |
| GET | /api/v1/auth/me | Current user |
| POST | /api/v1/auth/delete-account | `{password}`. Leaves matches, deletes videos, anonymizes the account |

Repeated wrong passwords get 429.

## Users
| POST | /api/v1/users/push-token | `{expo_push_token, language: "en"\|"ja"}` → 204. The phone gets this account's notifications (in that language) and stops getting any other account's |
| DELETE | /api/v1/users/push-token | Logging out: stop notifications to this phone → 204 |
| GET | /api/v1/users/{username} | Public profile (404 if blocked either way) |
| GET | /api/v1/users/{username}/highlights | Pinned clips |

## Matchmaking — live queue
| POST | /api/v1/matches/queue/join | `{target_letters: 3\|5}` — instant match if someone's waiting |
| GET | /api/v1/matches/queue/status | Poll while waiting (doubles as heartbeat, ~5s) |
| POST | /api/v1/matches/queue/leave | Exit queue |

`queue/join` and `queue/status` return `{in_queue, match_id?, queued_for_seconds?}`. When `match_id` appears, go to the match.

## Matchmaking — open games (async backstop)
| POST | /api/v1/matches/open/create | `{target_letters}` — leave a game for anyone. One per length: asking again returns the one already waiting |
| GET | /api/v1/matches/open/list | Browse open games (`?limit=` up to 50) |
| POST | /api/v1/matches/open/{id}/join | Take one (coin flip runs on join) |
| DELETE | /api/v1/matches/open/{id} | Cancel your own open game |

## Matches
| GET | /api/v1/matches/active | My active matches (lazy timeout check runs here) |
| GET | /api/v1/matches/history | Completed matches (`?limit=` up to 50, `?offset=`) |
| GET | /api/v1/matches/{id} | One match |
| POST | /api/v1/matches/{id}/forfeit | Quit; opponent wins |

Match state to render the dashboard: `player1_letters`, `player2_letters`, `target_letters`, `current_turn_user_id`, `current_set_clip_id` (a trick is on the table when non-null), `status`, `winner_id`.

## Clips — the one-take flow
1. `POST /api/v1/clips/upload/init` `{match_id, duration_seconds, file_size_bytes, trick_name?}` → `{clip_id, upload_url}`. Server decides set vs attempt from match state; enforces the one-take length window. One clip per turn: calling again returns the same `clip_id` with a fresh URL.
2. PUT the video bytes to `upload_url` (Content-Type: video/mp4). On submit the server copies it to a key no upload link can write to, so it cannot be swapped afterwards.
3. `POST /api/v1/clips/upload/complete/{clip_id}` `{landed: true|false, trick_name?}` — **the honor declaration.** Letters and turns are decided here. Returns updated match. Refused if no video was uploaded (400), the clock ran out (400, match forfeited), or storage is unreachable (503, retry).

| GET | /api/v1/clips/match/{id} | All completed clips in a match, oldest first |
| POST | /api/v1/clips/{id}/highlight | Pin to profile |
| DELETE | /api/v1/clips/{id}/highlight | Unpin |

## Moderation (Play Store UGC requirements)
| POST | /api/v1/moderation/report | `{reported_user_id, clip_id?, reason}` |
| POST | /api/v1/moderation/block/{user_id} | Block (ends your shared matches with no win or loss, never matched again, mutual invisibility) |
| DELETE | /api/v1/moderation/block/{user_id} | Unblock |
| GET | /api/v1/moderation/blocks | My block list |

## Web pages
| GET | /terms, /privacy | Policy pages |
| GET, POST | /delete-account | Account deletion without the app (Play requirement) |

## Config
| GET | /api/v1/config | Server-tunable timing: `camera_setup_seconds`, `camera_record_seconds`, timeouts, `game_lengths`, `max_clip_size_mb`, `min_age`, `terms_version` |

## Game rules encoded in the backend
- `current_set_clip_id == null` → current player films a **SET**. Declared landed → trick goes on the table, opponent attempts. Declared failed → no letter, opponent sets.
- `current_set_clip_id != null` → current player films an **ATTEMPT**. Declared landed → they take offense and set next. Declared failed → honor letter, setter keeps offense.
- Letters reach `target_letters` → match completed, other player wins, stats update.
- Turn clock: normal mode = minutes (live), long mode = hours (open). Hard clock: the upload and declaration must arrive before it hits zero, otherwise you forfeit the match (checked on reads and submits, plus a 60s background sweep). Timestamps are UTC with an explicit offset.
