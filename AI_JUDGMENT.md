# AI judgment

## Where AI helped
NightPulse was built with Claude (Anthropic) as a coding and analysis assistant: the cleaning pipeline, the SQL, the
Streamlit app, the statistical tests and the first draft of the written documents. The dashboard itself contains **no
language model**. "NightPulse Intelligence" and "Ask NightPulse" are rules on top of calculated numbers, so they cannot
invent a figure.

## How the output was checked

| Check | How | Result |
|---|---|---|
| The 12 answers | Written twice: DuckDB SQL on raw CSVs, and pandas in the app. An automated test compares them. | Match |
| Store cost | Code stops unless the allocated total equals 16 stores × 56 nights × ₹2,300 | ₹20,60,800 |
| Duplicate removal | Compared both copies of every repeated order_id after IST and city fixes | 0 disagreements |
| Cleaned row count | Compared with the planning estimate of 316,981 | Match |
| Waterfall and filters | Test walks 1,215 filter combinations and checks the bars add up | Pass |
| Experiment lift | Re-estimated with pre-launch adjustment (CUPED) | 14.9% both ways |

## One place the AI was wrong

**What happened.** In its first data profile, Claude counted "night orders" and averaged their GMV on all raw rows,
refund rows included. That showed 1,473 night orders **before night delivery had launched**, 640 night orders at stores
with no night shift, and a night basket of about ₹433–440.

**Why it was wrong.** Refunds are negative rows stamped exactly 6 hours after the original order. An evening order's
refund therefore looks like a night order, and the negative GMV drags the average down.

**How it was caught.** Orders before the launch date are impossible, so the count was rechecked on delivered orders only:
0 before launch, 0 at non-night stores. Night AOV is **₹475.08**, not about ₹437.

**What changed.** Refunds are moved to their own table and always reported against the original order's time.
4,303 refunds would otherwise fall in the wrong night/day bucket.

## Suggestions that were deliberately not followed
- A rule of "lift in orders means the promotion works" was rejected: margin per assigned user fell.
- Dividing ₹2,300 by only the store-nights that had orders was rejected: empty nights are still paid for.
- A chatbot calling a paid LLM API was left out: it adds cost and a way to hallucinate without adding evidence.
