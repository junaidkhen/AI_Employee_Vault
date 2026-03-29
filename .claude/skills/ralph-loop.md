# Skill: Ralph Wiggum Loop

Claude ko autonomous multi-step tasks complete karne deta hai bina exit kiye.

## How It Works

```
1. ralph_loop.py creates ralph_task_<id>.json
2. Claude starts working on the task
3. Claude tries to exit
4. stop.py hook intercepts:
   - Done file in /Done? → Allow exit ✅
   - Promise in output?  → Allow exit ✅
   - Max iterations?     → Allow exit ✅
   - Otherwise          → Block exit, re-inject prompt 🔄
5. Loop continues until complete
```

## Usage

```bash
# Basic task
python ralph_loop.py "Needs_Action folder ke sab files process karo"

# With done file (completion when file appears in Done/)
python ralph_loop.py "Weekly audit generate karo" --done-file "Briefings/weekly.md"

# Custom iterations
python ralph_loop.py "Inbox clean karo" --max-iter 5

# Status check
python ralph_loop.py --status

# Cancel
python ralph_loop.py --stop
```

## Completion Methods

| Method | How |
|--------|-----|
| Promise | Claude output mein `<promise>TASK_COMPLETE</promise>` likho |
| Done file | Task file `/Done` folder mein move ho |
| Max iterations | Safety limit reach ho (default: 10) |

## When to Use

- Needs_Action mein bahut saari files hain
- Multi-step workflows (email → plan → reply)
- CEO Briefing generate karna
- Scheduled autonomous tasks

## Example Output

```
Task ID     : a3f8b2c1
Prompt      : Process all Needs_Action files
Max iters   : 10
Iteration 1 → Claude works...
Iteration 2 → Claude continues...
✅ Complete (done_file found in /Done)
```
