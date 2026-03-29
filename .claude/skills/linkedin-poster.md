---
name: linkedin-poster
description: Generates and posts professional LinkedIn content for business promotion. Uses browser automation to draft or publish posts. Always requires human approval before posting (per Company Handbook).
allowed-tools: filesystem, playwright
version: 1.0
author: AI Employee Vault
created: 2026-02-28
---

# LinkedIn Poster Skill

## When To Use
- User says: "post on LinkedIn", "create LinkedIn post", "write a LinkedIn update"
- Email processed mentions sharing something on LinkedIn
- Scheduled content generation tasks
- User wants to promote a service, project, or insight

## Core Workflow

### Step 1: Read Context
```
Read /Company_Handbook.md
Note: Social media posting ALWAYS requires approval
Read /Dashboard.md for recent business activities
```

### Step 2: Generate Post Content
```
Use Claude to write compelling LinkedIn post about the given topic:
  - Professional but personable tone (Junaid Khan, Pakistan business owner)
  - 150-300 words
  - Include 3-5 relevant hashtags
  - Start with an attention-grabbing hook
  - Focus on value, insights, or thought leadership
  - Authentic — no corporate fluff
```

### Step 3: Create Approval Request
```
Create file: /Pending_Approval/APPROVAL_linkedin_{timestamp}.md

Frontmatter:
  action: post_linkedin
  details: {"topic": "...", "post_type": "post|draft", "content": "..."}
  status: pending_approval

Body:
  - Show full post preview
  - List hashtags separately
  - Remind: "Move to /Approved/ to post, /Rejected/ to cancel"
```

### Step 4: Browser Automation (After Approval)
```
When file moved to /Approved/:
  1. Open LinkedIn (https://www.linkedin.com/feed/)
  2. Check login status — if not logged in, prompt user
  3. Click "Start a post" button
  4. Type post content (slow-type to avoid detection)
  5. If post_type = "draft": close editor (LinkedIn auto-saves draft)
     If post_type = "post": click "Post" button
  6. Confirm success
  7. Log to Dashboard.md
```

## Playwright MCP Tool Sequence (for actual posting)
```
browser_navigate → https://www.linkedin.com/feed/
browser_screenshot → verify page/login state
browser_click → "Start a post" trigger button
browser_type → post content in editor
browser_click → "Post" button (or close for draft)
browser_screenshot → confirm post published
```

## Post Templates by Type

### Business Update
```
Hook: "[Exciting news / We just / I'm thrilled to share]..."
Body: What happened, why it matters, key insight
CTA: "What do you think? / Drop a comment / Let's connect"
Tags: #Pakistan #Business #[Industry] #Entrepreneurship #AI
```

### Thought Leadership
```
Hook: "Unpopular opinion: [bold statement]"
Body: Supporting argument, personal experience, data point
CTA: "Agree or disagree? Let me know below"
Tags: #Leadership #[Topic] #BusinessInsights #Growth
```

### Service Promotion
```
Hook: "Are you struggling with [problem]?"
Body: Solution description, benefits, social proof
CTA: "DM me to discuss / Link in bio / Comment 'interested'"
Tags: #[Service] #Pakistan #[Industry] #Freelance
```

## Output Format

### Approval File Created:
```
✓ Approval request: /Pending_Approval/APPROVAL_linkedin_{timestamp}.md
→ Review the post preview
→ Move to /Approved/ to publish on LinkedIn
→ Move to /Rejected/ to cancel
```

### After Posting:
```
✓ Posted to LinkedIn: [post title/topic]
→ Log entry: Dashboard.md updated
→ Log file: /Logs/{date}_linkedin.md
```

## Error Handling
- LinkedIn login required → Show browser, prompt user to log in once
- Playwright not installed → Log error, provide install command
- Post button not found → Take screenshot, log selector issue
- Network error → Retry once, then log failure

## Integration Points
- **approval-handler**: Routes approval decisions
- **filesystem_watcher.py**: Executes `post_linkedin` action on approval
- **post_to_linkedin.py**: Playwright automation script
- **linkedin_poster.py**: CLI tool for generating posts

## Example Usage

### User Input:
"Post on LinkedIn about our new AI automation service"

### Generated Approval File:
```
/Pending_Approval/APPROVAL_linkedin_20260228_1430.md

Action: post_linkedin
Post Preview:
  "We've been quietly building something powerful...
   [150-word post about AI automation]
   #AI #Pakistan #Automation #BusinessGrowth #Technology"
```

### After Approval:
```
→ Browser opens LinkedIn
→ Post typed and published
→ Dashboard updated: "[2026-02-28 14:32] POSTED: LinkedIn - AI automation service"
```
