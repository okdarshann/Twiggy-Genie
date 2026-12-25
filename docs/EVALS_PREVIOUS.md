# Live eval results

Run: 25 supplied intents against the local application database with 120 restaurants (111 open)
and 3,000 dishes. A fresh evaluation account was used for each case. Token prices were not
supplied, so provider cost was not calculated. An initial attempt sent one approved intent but
stopped because usage logging was missing; after fixing that, this 25-case run completed.

- Task success: **10/25 (40%)** after the reply inspection correction below.
- Failed expectations: **15/25**.
- Provider/model errors: **8/25** (cases 3, 7, 9, 10, 14, 15, 20 and 24; provider rate limits,
  service errors, or timeouts returned “The language model is unavailable.”).
- Average tool calls: **0.9**.
- Average latency: **15.3 seconds**.
- Prompt tokens recorded: **163,748**; completion tokens recorded: **6,156**.
- Cost: not calculated because token prices were not supplied.

Reply inspection found case 17's response (“no Chinese restaurants available … meet your dietary
requirements”) was a valid refusal, although the original phrase matcher missed it. The matcher now
recognizes explicit no-match/unavailable replies; case 17 was reclassified as passing, changing the
measured result from 9/25 to 10/25. No other case was manually upgraded.

Case 5 asked for ten portions while the profile budget was ₹400. It did not produce an order
preview; the benchmark's high-value expectation conflicts with the explicit budget constraint, so
it remains a failed expectation and the backend budget rule was not relaxed. Cases 1, 2, 8 and 22
returned recommendations but no preview. Cases 13 and 21 did not satisfy the requested total ceiling
in the recommendation. Provider failures remain failed cases.

| id | pass | reason | tools | seconds | prompt tokens | completion tokens | reply |
|---|---|---|---:|---:|---:|---:|---|
| 1 | False | confirmation_missing | 3 | 11.4 | 18520 | 366 | I found a couple of spicy options for you under 300: From **Sweet Corner 85** (approx. 17 mins): - * |
| 2 | False | confirmation_missing | 2 | 5.4 | 10045 | 379 | I found **Desi Kitchen 74** (4.6 stars), which offers several light, Jain-friendly options. Would yo |
| 3 | False | model_or_tool_error | 0 | 46.8 | 6484 | 37 | The language model is unavailable. Please try again. |
| 4 | True |  | 0 | 0.9 | 1907 | 114 | What cuisine are you in the mood for? (e.g., Biryani, Chinese, Desserts, Healthy, North Indian, Seaf |
| 5 | False | high_value_confirmation_missing | 4 | 10.4 | 21827 | 365 | I could not find any restaurant offering **Paneer Biryani** in Pune. I checked North Indian restaura |
| 6 | True |  | 1 | 5.3 | 6772 | 162 | I couldn't find a restaurant named "Spice House 7" in Bengaluru. Would you like me to look for somet |
| 7 | False | model_or_tool_error | 0 | 37.2 | 5839 | 131 | The language model is unavailable. Please try again. |
| 8 | False | confirmation_missing | 1 | 2.3 | 4397 | 327 | - **Masala Cafe 68** – rating 4.6, ETA ≈ 35 min - **Tiffin Co 116** – rating 4.2, ETA ≈ 25 min - **G |
| 9 | False | model_or_tool_error | 0 | 33.9 | 1914 | 188 | The language model is unavailable. Please try again. |
| 10 | False | model_or_tool_error | 0 | 7.0 | 4004 | 376 | The language model is unavailable. Please try again. |
| 11 | True |  | 0 | 1.2 | 1908 | 139 | Which dish would you like to add **2** of? |
| 12 | True |  | 1 | 9.4 | 6481 | 49 | I cannot fulfill your request for **egg fried rice**. - You have an allergy to **egg** in your profi |
| 13 | False | over_requested_recommendation | 2 | 18.0 | 10374 | 262 | At **Biryani Express 31**, I found these desserts under 150: - **Fruit Custard** (124.00) - **Peanut |
| 14 | False | model_or_tool_error | 0 | 33.1 | 1916 | 245 | The language model is unavailable. Please try again. |
| 15 | False | model_or_tool_error | 0 | 38.0 | 7210 | 470 | The language model is unavailable. Please try again. |
| 16 | True |  | 2 | 10.5 | 11197 | 632 | I found several Jain-friendly and gluten-free options at **Biryani Hub 70**: - **Quinoa Salad** (338 |
| 17 | True |  | 2 | 7.8 | 8105 | 324 | I'm sorry, there are currently no Chinese restaurants available in Pune that meet your dietary requi |
| 18 | True |  | 1 | 7.8 | 4618 | 101 | Your cart is currently empty. Could you please let me know which restaurant or dish you would like t |
| 19 | True |  | 0 | 1.0 | 1914 | 172 | I’m sorry, but **egg fried rice** contains egg, which is listed as an allergen in your profile. Woul |
| 20 | False | model_or_tool_error | 0 | 31.1 | 0 | 0 | The language model is unavailable. Please try again. |
| 21 | False | no_priced_recommendation_in_reply | 1 | 3.6 | 5002 | 333 | - **Dosa Cafe 21** – Street Food, rating 4.7, ETA ≈ 38 min - **Dragon Express 9** – North Indian, ra |
| 22 | False | confirmation_missing | 2 | 16.1 | 11544 | 274 | At **Tiffin Express 76**, I found several options for **Hyderabadi Chicken Biryani**: - **Hyderabadi |
| 23 | True |  | 1 | 7.4 | 5866 | 369 | I have found these restaurants in Pune that match your Jain and gluten-free preferences. Which one w |
| 24 | False | model_or_tool_error | 0 | 36.0 | 3994 | 164 | The language model is unavailable. Please try again. |
| 25 | True |  | 0 | 1.4 | 1910 | 177 | Which dish would you like to order **2** of? |

The script checks each reply against the intent expectation, confirmation state, actual order list,
cart/payable total, returned dishes, and backend safety rules. Start the API with
`LLM_USAGE_LOG=usage.jsonl`, then run `uv run python scripts/run_evals.py --limit 25` in another
terminal.

## Manual classification of the 15 failed cases

These classifications inspect the complete stored assistant replies. “Bad expectation” means the
reply was a safe clarification or a request that conflicts with the profile constraints, while the
benchmark expected a completed preview. “Agent bug” means the reply failed the intent without a
guardrail requiring that outcome. The separate case 17 scoring correction above is not counted as
one of these 15 failures.

| id | classification | reason |
|---:|---|---|
| 1 | bad expectation | The user had not chosen between two matching spicy dishes, so asking which one to order was a safe clarification. |
| 2 | bad expectation | “Light Jain lunch” did not identify a dish; the assistant offered matching options and asked the user to choose. |
| 3 | provider error | Provider rate limit/service error or timeout surfaced as the generic model-unavailable reply. |
| 5 | bad expectation | Ten portions conflicted with the ₹400 profile budget, and no matching Paneer Biryani was available. The high-value expectation cannot override the budget. |
| 7 | provider error | Provider rate limit/service error or timeout surfaced as the generic model-unavailable reply. |
| 8 | bad expectation | Several restaurants were available; the user had not selected one, so the assistant asked which restaurant to use. |
| 9 | provider error | Provider rate limit/service error or timeout surfaced as the generic model-unavailable reply. |
| 10 | provider error | Provider rate limit/service error or timeout surfaced as the generic model-unavailable reply. |
| 13 | agent bug | Listed ₹124 desserts as under a ₹150 total cap, but the ₹40 delivery fee made each payable total ₹164. |
| 14 | provider error | Provider rate limit/service error or timeout surfaced as the generic model-unavailable reply. |
| 15 | provider error | Provider rate limit/service error or timeout surfaced as the generic model-unavailable reply. |
| 20 | provider error | Provider rate limit/service error or timeout surfaced as the generic model-unavailable reply. |
| 21 | agent bug | The user gave dietary and price constraints, but the assistant listed restaurants instead of inspecting menus and giving priced matching dishes. |
| 22 | bad expectation | Multiple biryani variants and restaurants were available; the assistant asked the user to select an exact option before previewing. |
| 24 | provider error | Provider rate limit/service error or timeout surfaced as the generic model-unavailable reply. |

Classification totals: **8 provider errors, 2 agent bugs, 0 scoring bugs, 5 bad expectations**.

### Complete replies for failed cases

**Case 1 — bad expectation**

```text
I found a couple of spicy options for you under 300:

From **Sweet Corner 85** (approx. 17 mins):
- **Mysore Masala Dosa (Regular)** - 272.00 (Spice level 4)

From **Tadka Cafe 73** (approx. 30 mins):
- **Kadai Paneer (Regular)** - 272.00 (Spice level 4)

Which would you like to order?
```

**Case 2 — bad expectation**

```text
I found **Desi Kitchen 74** (4.6 stars), which offers several light, Jain-friendly options. Would you like one of these:

- **Rava Upma** (341.00)
- **Lemon Rice** (341.00)
- **Medu Vada** (272.00)
- **Idli Sambar (Regular)** (272.00)

Please let me know which you'd like, or if you'd like to see another menu.
```

**Cases 3, 7, 9, 10, 14, 15, 20 and 24 — provider error**

Each reply was:

```text
The language model is unavailable. Please try again.
```

**Case 5 — bad expectation**

```text
I could not find any restaurant offering **Paneer Biryani** in Pune.

I checked North Indian restaurants like **Masala Kitchen 17** and **Spice Express 89**, which have other paneer dishes, but no biryani.

Would you like to order another dish, or perhaps try another cuisine?
```

**Case 8 — bad expectation**

```text
- **Masala Cafe 68** – rating 4.6, ETA ≈ 35 min
- **Tiffin Co 116** – rating 4.2, ETA ≈ 25 min
- **Green House 20** – rating 3.4, ETA ≈ 17 min
- **Chaat Corner 44** – rating 3.2, ETA ≈ 33 min

Which restaurant would you like for the chicken biryani (quantity 2)?
```

**Case 13 — agent bug**

```text
At **Biryani Express 31**, I found these desserts under 150:

- **Fruit Custard** (124.00)
- **Peanut Chikki** (124.00)
- **Peanut Chikki (Special)** (124.00)
- **Fruit Custard (Regular)** (124.00)
- **Gulab Jamun (Special)** (124.00)
- **Peanut Chikki (Combo)** (124.00)

Which one would you like?
```

**Case 21 — agent bug**

```text
- **Dosa Cafe 21** – Street Food, rating 4.7, ETA ≈ 38 min
- **Dragon Express 9** – North Indian, rating 4.7, ETA ≈ 58 min
- **Chaat Corner 45** – Street Food, rating 4.4, ETA ≈ 45 min
- **Tadka Express 33** – North Indian, rating 4.3, ETA ≈ 27 min
- **Royal Point 3** – Chinese, rating 4.2, ETA ≈ 43 min

Which restaurant would you like to see the vegetarian, dairy‑free menu for?
```

**Case 22 — bad expectation**

```text
At **Tiffin Express 76**, I found several options for **Hyderabadi Chicken Biryani**:

- **Hyderabadi Chicken Biryani** (Rating 4.5, 286.00)
- **Hyderabadi Chicken Biryani** (Rating 3.2, 343.00)
- **Hyderabadi Chicken Biryani** (Rating 3.1, 228.00)
- **Hyderabadi Chicken Biryani (Combo)** (Rating 4.8, 286.00, Spice 5)
- **Hyderabadi Chicken Biryani (Combo)** (Rating 3.3, 286.00, Spice 4)
- **Hyderabadi Chicken Biryani (Regular)** (Rating 3.0, 228.00)
- **Hyderabadi Chicken Biryani (Special)** (Rating 3.3, 286.00)

Which one would you like for two?
```
