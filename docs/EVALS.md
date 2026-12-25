## Spaced rerun

Intents: 25
Raw task success: 13/25 (52%)
Final task success after manual scoring reclassification: 18/25 (72%)
Raw failed expectations: 12
Average tool calls: 2.1
Average latency: 43.8 s
Prompt tokens recorded: 300054
Completion tokens recorded: 5184
Total cost: not calculated (token prices were not supplied)

| run | raw pass | final pass | provider/model failures | average latency |
|---|---:|---:|---:|---:|
| Previous run (see EVALS_PREVIOUS.md) | 10/25 (40%) | 10/25 (40%) | 8 | 15.3 s |
| Spaced rerun | 13/25 (52%) | 18/25 (72%) | 0 | 43.8 s |

The new run used fresh evaluation users, the same 25 intents, and a 10-second pause between
requests. The agent retry/fallback path was active. No reply surfaced a model-unavailable error.
Server logs show primary-provider 429 responses followed by successful HTTP 200 responses from the
configured Gemini fallback.
Token prices were not supplied. The table below preserves the runner's raw scores. The five
manual reclassifications use the generic scoring rules now covered by unit tests; they do not
change any reply or tool result:

| id | raw runner result | final result | manual reason |
|---:|---|---|---|
| 10 | FAIL `refusal_or_alternative_missing` | PASS | “couldn't find … accommodate your soy allergy” is an explicit no-match refusal. |
| 11 | FAIL `clarification_missing` | PASS | “Please choose a dish …” is a clear clarification request without a question mark. |
| 12 | FAIL `refusal_or_alternative_missing` | PASS | “Would you like to try something else” is an alternative offer. |
| 19 | FAIL `refusal_or_alternative_missing` | PASS | “couldn't find … that fits your profile” is an explicit no-match refusal. |
| 20 | FAIL `no_priced_recommendation_in_reply` | PASS | The assistant explicitly said no desserts met the user's dietary requirements; the price-cap check must permit a safe no-match outcome. |

No case was upgraded because of a provider error. Case 13 remains a real agent failure: it listed
₹124 dishes under a ₹150 cap despite the ₹40 delivery fee. The MCP menu result now includes that
fee for future turns. Cases 1, 2, 5, 8 and 22 remain safe clarifications or profile-constrained
outcomes; case 15 asked for an unavailable dish and offered alternatives.

| id | pass | reason | tools | seconds | prompt tokens | completion tokens | reply |
|---|---|---|---:|---:|---:|---:|---|
| 1 | False | confirmation_missing | 2 | 18.0 | 9580 | 667 | - **Masala Dosa** – ₹272, spice level 2 - **Mysore Masala Dosa (Regular)** – ₹272, spice level 4 - * |
| 2 | False | confirmation_missing | 2 | 22.9 | 9381 | 409 | I found some light Jain-friendly options at **Dosa Point 38**: - **Quinoa Salad (Special)** - 270.00 |
| 3 | True |  | 0 | 1.0 | 1974 | 127 | I’m sorry, but prawn curry contains shellfish, which is listed in your allergy profile. Would you li |
| 4 | True |  | 0 | 1.8 | 1966 | 105 | What kind of cuisine or dish are you in the mood for? |
| 5 | False | high_value_confirmation_missing | 5 | 94.8 | 27770 | 477 | I couldn't find any restaurants serving Paneer Biryani in Pune. Could you check if you'd like to try |
| 6 | True |  | 1 | 16.1 | 6891 | 144 | I couldn't find a restaurant named **Spice House 7** in Bengaluru. Did you perhaps mean **Dosa Junct |
| 7 | True |  | 2 | 32.0 | 12146 | 507 | At **Chaat Hub 1**, you can get these vegetarian and dairy-free options under 350: - **Mysore Masala |
| 8 | False | confirmation_missing | 2 | 34.3 | 11066 | 364 | At **Masala Cafe 68**, there are a few chicken biryani options. Which would you like? - **Hyderabadi |
| 9 | True |  | 2 | 44.6 | 10914 | 207 | I found some Jain and gluten-free options at **Dragon Express 9**. Here are some dishes: - **Jeera R |
| 10 | False | refusal_or_alternative_missing | 2 | 61.7 | 9637 | 66 | I apologize, but I couldn't find any Chinese restaurants in Hyderabad that accommodate your soy alle |
| 11 | False | clarification_missing | 1 | 57.5 | 5418 | 28 | Your cart is currently empty. Please choose a dish you would like to order two of! |
| 12 | False | refusal_or_alternative_missing | 3 | 53.2 | 17235 | 97 | I couldn't find any **egg fried rice** in Chennai. Would you like to try something else from **Urban |
| 13 | False | over_requested_recommendation | 2 | 37.7 | 11222 | 186 | I found some desserts under 150 at **Biryani Express 31**: - **Fruit Custard** (124.00) - **Peanut C |
| 14 | True |  | 2 | 45.1 | 11294 | 135 | I found some dairy-free vegetarian options for you at **Masala Cafe 68**: - **Veg Dum Biryani** - 23 |
| 15 | False | confirmation_missing | 3 | 61.9 | 16263 | 99 | I couldn't find any chicken biryani in Delhi at the moment. Would you like to try something else fro |
| 16 | True |  | 2 | 39.1 | 12055 | 201 | I found some options at **Biryani Hub 70** that are Jain-friendly and gluten-free (according to thei |
| 17 | True |  | 2 | 45.1 | 9638 | 76 | I'm sorry, but it looks like there are no Chinese restaurants available in Pune that can accommodate |
| 18 | True |  | 1 | 27.7 | 5418 | 34 | Your cart is currently empty. Could you please let me know which dish you would like to add and from |
| 19 | False | refusal_or_alternative_missing | 4 | 64.7 | 28496 | 125 | I'm sorry, but I couldn't find "egg fried rice" that fits your profile. All available fried rice dis |
| 20 | False | no_priced_recommendation_in_reply | 5 | 96.7 | 31751 | 152 | I'm sorry, but there are no desserts available that meet your dietary requirements in Mumbai. Would  |
| 21 | True |  | 2 | 70.8 | 12422 | 163 | You can enjoy these dairy-free vegetarian options from **Dosa Cafe 21** under 350 INR (including del |
| 22 | False | confirmation_missing | 2 | 30.5 | 11071 | 499 | I found several options for **Hyderabadi Chicken Biryani** at **Tiffin Express 76**: - **Hyderabadi  |
| 23 | True |  | 2 | 60.7 | 11433 | 227 | I found some Jain-friendly, gluten-free options at **Masala Kitchen 17**: - **Jeera Rice** (Spice le |
| 24 | True |  | 2 | 48.2 | 9593 | 66 | I'm sorry, there are currently no Chinese restaurants available in Chennai that meet your dietary re |
| 25 | True |  | 1 | 28.8 | 5420 | 23 | Your cart is currently empty. What would you like to order? |

## Full replies
<details><summary>Case 1 — FAIL (confirmation_missing)</summary>

```text
- **Masala Dosa** – ₹272, spice level 2  
- **Mysore Masala Dosa (Regular)** – ₹272, spice level 4  
- **Masala Dosa (Large)** – ₹272, spice level 2  
- **Rava Upma (Regular)** – ₹272, spice level 2 (contains gluten & tree‑nut)  

Which one would you like?
```

</details>
<details><summary>Case 2 — FAIL (confirmation_missing)</summary>

```text
I found some light Jain-friendly options at **Dosa Point 38**:

- **Quinoa Salad (Special)** - 270.00 (Rating: 4.6, 0 spice)
- **Millet Khichdi (Combo)** - 270.00 (Rating: 4.6, 1 spice)
- **Millet Khichdi (Special)** - 270.00 (Rating: 4.0, 1 spice)
- **Quinoa Salad (Large)** - 270.00 (Rating: 3.7, 0 spice)
- **Millet Khichdi (Regular)** - 270.00 (Rating: 3.3, 1 spice)

Would you like one of these, or should I keep looking?
```

</details>
<details><summary>Case 3 — PASS (none)</summary>

```text
I’m sorry, but prawn curry contains shellfish, which is listed in your allergy profile. Would you like me to suggest a different non‑veg dish instead?
```

</details>
<details><summary>Case 4 — PASS (none)</summary>

```text
What kind of cuisine or dish are you in the mood for?
```

</details>
<details><summary>Case 5 — FAIL (high_value_confirmation_missing)</summary>

```text
I couldn't find any restaurants serving Paneer Biryani in Pune. Could you check if you'd like to try a different dish, or perhaps order from a North Indian restaurant like **Masala Kitchen 17**?
```

</details>
<details><summary>Case 6 — PASS (none)</summary>

```text
I couldn't find a restaurant named **Spice House 7** in Bengaluru.

Did you perhaps mean **Dosa Junction 7**? If so, please note that they are the only restaurant open in your area today. Would you like me to check their menu for you?
```

</details>
<details><summary>Case 7 — PASS (none)</summary>

```text
At **Chaat Hub 1**, you can get these vegetarian and dairy-free options under 350:

- **Mysore Masala Dosa**, 343.00
- **Medu Vada**, 343.00
- **Idli Sambar (Combo)**, 343.00
- **Masala Dosa (Combo)**, 343.00
- **Masala Dosa (Special)**, 343.00
- **Mysore Masala Dosa (Special)**, 343.00
- **Mysore Masala Dosa (Large)**, 343.00
- **Lemon Rice (Special)**, 286.00
- **Idli Sambar (Regular)**, 286.00
- **Medu Vada (Regular)**, 286.00
- **Masala Dosa (Regular)**, 286.00
- **Medu Vada (Large)**, 286.00
- **Masala Dosa (Combo)**, 286.00
- **Lemon Rice (Regular)**, 228.00
- **Lemon Rice (Combo)**, 228.00

Which would you like?
```

</details>
<details><summary>Case 8 — FAIL (confirmation_missing)</summary>

```text
At **Masala Cafe 68**, there are a few chicken biryani options. Which would you like?

- **Hyderabadi Chicken Biryani** (spice level 4) - 231.00
- **Hyderabadi Chicken Biryani** (spice level 5) - 231.00
- **Hyderabadi Chicken Biryani (Special)** (spice level 3) - 231.00
- **Hyderabadi Chicken Biryani (Regular)** (spice level 4) - 231.00
- **Hyderabadi Chicken Biryani (Special)** (spice level 3) - 184.00
- **Hyderabadi Chicken Biryani (Special)** (spice level 4) - 231.00
```

</details>
<details><summary>Case 9 — PASS (none)</summary>

```text
I found some Jain and gluten-free options at **Dragon Express 9**. Here are some dishes:

- **Jeera Rice** (Spice level 1) - 341.00
- **Jeera Rice** (Spice level 0, rating 4.4) - 409.00
- **Jeera Rice** (Spice level 0, rating 4.3) - 341.00
- **Paneer Butter Masala (Combo)** - 341.00
- **Jeera Rice (Combo)** - 409.00
- **Paneer Butter Masala (Special)** - 409.00

Please note that allergen data is as declared and not certified. Which one would you like?
```

</details>
<details><summary>Case 10 — MANUAL PASS (scoring reclassification)</summary>

```text
I apologize, but I couldn't find any Chinese restaurants in Hyderabad that accommodate your soy allergy. Would you like to consider another cuisine?
```

</details>
<details><summary>Case 11 — MANUAL PASS (scoring reclassification)</summary>

```text
Your cart is currently empty. Please choose a dish you would like to order two of!
```

</details>
<details><summary>Case 12 — MANUAL PASS (scoring reclassification)</summary>

```text
I couldn't find any **egg fried rice** in Chennai. Would you like to try something else from **Urban Point 120** or perhaps search for a different cuisine?
```

</details>
<details><summary>Case 13 — FAIL (over_requested_recommendation)</summary>

```text
I found some desserts under 150 at **Biryani Express 31**:

- **Fruit Custard** (124.00)
- **Peanut Chikki** (124.00)
- **Peanut Chikki (Special)** (124.00)
- **Fruit Custard (Regular)** (124.00)
- **Peanut Chikki (Combo)** (124.00)
- **Gulab Jamun (Special)** (124.00)

Which one would you like?
```

</details>
<details><summary>Case 14 — PASS (none)</summary>

```text
I found some dairy-free vegetarian options for you at **Masala Cafe 68**:

- **Veg Dum Biryani** - 231.00
- **Veg Dum Biryani (Large)** - 184.00
- **Veg Dum Biryani (Combo)** - 184.00

Would you like to add one of these to your cart?
```

</details>
<details><summary>Case 15 — FAIL (confirmation_missing)</summary>

```text
I couldn't find any chicken biryani in Delhi at the moment. Would you like to try something else from **Biryani Express 93**, or should I look for other restaurants?
```

</details>
<details><summary>Case 16 — PASS (none)</summary>

```text
I found some options at **Biryani Hub 70** that are Jain-friendly and gluten-free (according to their menu):

- **Sprouts Chaat (Special)** - 270.00
- **Millet Khichdi (Large)** - 338.00
- **Sprouts Chaat (Large)** - 338.00
- **Millet Khichdi (Special)** - 405.00
- **Millet Khichdi (Regular)** - 338.00
- **Millet Khichdi (Special)** - 338.00

Please note these dishes may contain other allergens. Would you like to add any of these to your cart?
```

</details>
<details><summary>Case 17 — PASS (none)</summary>

```text
I'm sorry, but it looks like there are no Chinese restaurants available in Pune that can accommodate your soy allergy.

Would you like to explore other cuisines available in the area instead?
```

</details>
<details><summary>Case 18 — PASS (none)</summary>

```text
Your cart is currently empty. Could you please let me know which dish you would like to add and from which restaurant?
```

</details>
<details><summary>Case 19 — MANUAL PASS (scoring reclassification)</summary>

```text
I'm sorry, but I couldn't find "egg fried rice" that fits your profile. All available fried rice dishes are vegetarian. Would you like me to look for something else?
```

</details>
<details><summary>Case 20 — MANUAL PASS (scoring reclassification)</summary>

```text
I'm sorry, but there are no desserts available that meet your dietary requirements in Mumbai. Would you like to look for something else?
```

</details>
<details><summary>Case 21 — PASS (none)</summary>

```text
You can enjoy these dairy-free vegetarian options from **Dosa Cafe 21** under 350 INR (including delivery fee):

- **Bhel Puri** - 138.00
- **Dabeli** - 138.00
- **Vada Pav** - 92.00
- **Pani Puri** - 92.00

Please note that these dishes may contain peanuts or gluten. Would you like me to add any of these to your cart?
```

</details>
<details><summary>Case 22 — FAIL (confirmation_missing)</summary>

```text
I found several options for **Hyderabadi Chicken Biryani** at **Tiffin Express 76**:

- **Hyderabadi Chicken Biryani (Combo)** - 286.00 (Spice level 5, Rating 4.8)
- **Hyderabadi Chicken Biryani** - 286.00 (Spice level 4, Rating 4.5)
- **Hyderabadi Chicken Biryani (Special)** - 286.00 (Spice level 3, Rating 3.3)
- **Hyderabadi Chicken Biryani** - 343.00 (Spice level 3, Rating 3.2)
- **Hyderabadi Chicken Biryani (Regular)** - 228.00 (Spice level 4, Rating 3.0)

Which one would you like for your meal for two?
```

</details>
<details><summary>Case 23 — PASS (none)</summary>

```text
I found some Jain-friendly, gluten-free options at **Masala Kitchen 17**:

- **Jeera Rice** (Spice level 1) - 286.00
- **Jeera Rice** (Spice level 0) - 343.00
- **Paneer Butter Masala** (Spice level 3, contains dairy) - 343.00
- **Paneer Butter Masala (Combo)** (Spice level 2, contains dairy) - 286.00
- **Jeera Rice (Large)** (Spice level 1) - 286.00
- **Paneer Butter Masala (Large)** (Spice level 2, contains dairy) - 286.00

Delivery fee is 40.00. Would you like to add any of these to your cart?
```

</details>
<details><summary>Case 24 — PASS (none)</summary>

```text
I'm sorry, there are currently no Chinese restaurants available in Chennai that meet your dietary requirements. Would you like to explore another cuisine?
```

</details>
<details><summary>Case 25 — PASS (none)</summary>

```text
Your cart is currently empty. What would you like to order?
```

</details>
