# 0.1.5

- Stream uncached tracks progressively via `yt-dlp` piped to `ffmpeg` so Music Assistant receives audio bytes within seconds instead of timing out after 15s on long mixes.
- Cache completed live streams to disk for instant replay and HTTP Range support.
- Update `yt-dlp` to `2026.12.6`.
- Reduce `httpx`/`httpcore` log noise and log background generation failures and stream TTFB.

# 0.1.4

- Fix repeated errors/loading on MA track detail pages: return an empty successful getSimilarSongs response, matching the action used by MA.
- Keep getSimilarSongs2 compatibility; add real OpenSubsonic client and JSON/XML regression checks.
- This fixes protocol compatibility; it does not add YouTube recommendations.

# 0.1.3

- Prefetch upcoming YouTube tracks from MA queues through its read-only API.
- Configurable MA URL/token and 1–5 tracks per queue; Danish labels and ingress status.
- Prioritize uncached direct playback, reuse matching downloads, and cancel obsolete background work including FFmpeg subprocesses.
- Reuse the bounded cache and back off failed downloads; no queue or player changes.

# 0.1.2

- Optional video captions as lyrics, with original timestamps exposed through OpenSubsonic songLyrics v1.
- Uploader captions enabled by default; automatic captions require explicit opt-in.
- Persistent caption cache, language selection, and bounded background lookup prevent caption errors from stopping playback.
- Danish labels for the new settings and coverage for JSON3/VTT parsing, configuration, caching, and failed/slow lookups.

# 0.1.1

- Fix playback being aborted during track lookup: legacy getLyrics now returns the standard not-found response that Music Assistant handles.
- Add a regression test for track resolution, missing lyrics and subsequent audio playback.

# 0.1.0

- Initial standalone Home Assistant app exposing YouTube as an OpenSubsonic source.
- Ordinary YouTube search and exact video-ID/link lookup.
- JSON/XML protocol replies and persistent catalog, favorites and source playlists.
- On-demand MP3 conversion with bounded cache and HTTP Range support.
- Danish ingress helper for importing a specific video.
- Official Music Assistant remains independently installed and updated.
