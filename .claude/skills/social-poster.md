# Social Media Poster Skill

Generate and queue social media posts across LinkedIn, Twitter/X, Facebook, and Instagram for human approval.

## Trigger
When user asks to post on social media, create a tweet, write a LinkedIn post, or share on Facebook/Instagram.

## How to Use

```bash
# Single platform
python Watcher/social_poster.py linkedin "topic or idea"
python Watcher/social_poster.py twitter "topic or idea"
python Watcher/social_poster.py facebook "topic or idea"
python Watcher/social_poster.py instagram "topic" --image /path/to/image.jpg

# All platforms at once
python Watcher/social_poster.py all "weekly business update"

# List pending posts
python Watcher/social_poster.py --list
```

## Approval Workflow
1. Posts are queued in `Pending_Approval/` as `<platform>_YYYYMMDD_HHMMSS.md`
2. Human reviews content
3. Move file to `Done/` → **auto-posts** via Playwright
4. Delete file → rejected

## Platform Limits
- LinkedIn: 150-300 words, 3-5 hashtags
- Twitter/X: **280 chars max**, 2-3 hashtags
- Facebook: 100-200 words, 2-3 hashtags
- Instagram: 50-150 words + 10-15 hashtags (requires image for actual post)

## Direct Playwright Scripts (for testing)
```bash
python Watcher/post_to_twitter.py --test "tweet content"
python Watcher/post_to_facebook.py --test "post content"
python Watcher/post_to_instagram.py --test "caption" /path/to/image.jpg
```

## Session Login (first time)
Each platform uses a persistent Chromium session in `secrets/<platform>_session/`.
First run opens browser for manual login. Session is saved for all future runs.
