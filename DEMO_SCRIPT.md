# Four-minute demo

Before recording, launch the app without Gemini, use a fresh browser tab, and keep [the test log](reports/tests.txt), [Inspector capture](reports/inspector.json) and [evaluation report](EVALUATION_REPORT.md) open. Hide bearer tokens, real addresses, group links and provider settings.

| Time | Action | Talking point |
|---|---|---|
| 0:00–0:25 | Set Bengaluru, vegetarian, peanut and ₹500. Keep coordinates blank. | “Every guest gets a separate account. The same backend applies these choices in the browser and through MCP.” |
| 0:25–1:00 | Send “Order something spicy under ₹300 within 30 minutes, no peanuts.” Expand the trace. | “The local planner used a real MCP client. D2114 is ₹272, spice 4, with 12 minutes of preparation and 7 minutes of travel. The menu lists no peanut. Cross-contact is unknown.” |
| 1:00–1:30 | Send “Make it two”, then “yes”. | “The total would be ₹544. The server kept one serving. That yes has no current review.” |
| 1:30–2:00 | Click Review order. Approve once, show the live order and cancel promptly. | “Placement consumes the preview in a database transaction. Cancellation is available only before preparation.” |
| 2:00–2:45 | Set Pune, vegetarian, ₹3,000 and no allergens. Request “Order 10 kadai paneer”. Approve once and check Orders. Close Orders and approve again. | “At ₹2,280 the first approval creates no order. The server rotates the ID. A second decision is required even from another MCP client.” |
| 2:45–3:15 | Open the Inspector capture and SDK smoke output. | “All eight tools have input and output schemas. The SDK smoke test also verifies authentication, a blocked allergen and replay rejection.” |
| 3:15–4:00 | Show the strict and recovery reports separately. | “34 of 40 strict scenarios passed. Pune lacks paneer biryani and the ten-serving minimum exceeds the supplied budget. The separate recovery test changes the customer request and demonstrates the two-step rule.” |

For a longer demonstration, use a fresh Hyderabad guest with a ₹900 budget. Try “Order a paneer biryani”, “Make it two”, “Swap it for something less spicy”, “Remove one”, “What is the total?”, “Yes, place the order”, then “Track my order”. This path is covered by `test_full_conversation`. Use typed input if microphone support is unavailable.
