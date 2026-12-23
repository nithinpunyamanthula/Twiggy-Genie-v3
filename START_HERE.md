# Run Twiggy Genie on Windows

1. Use 64-bit Python 3.12 on an x64 Windows laptop. The [Python Windows downloads](https://www.python.org/downloads/windows/) page provides installers. Enable the Python launcher or add Python to PATH during setup.
2. Extract the whole ZIP into a writable folder such as `C:\Projects\Twiggy-Genie`. Open the extracted folder containing `START.bat`.
3. Double-click **START.bat**. Leave its console open. It creates a local environment and starts the API, the MCP server, the simulator and the compiled React app. A GitHub checkout requires internet for the first installation. The separate offline Windows package includes wheels for CPython 3.12 x64. Other supported Python versions, 3.11–3.14, need internet for the first install. Python 3.12 is the tested dependency target.
4. The browser opens automatically. The normal address is [127.0.0.1:8001](http://127.0.0.1:8001/). If a port is occupied, use the address printed in the console.
5. Press Ctrl+C in the console to stop. Double-click **VERIFY.bat** to run independent tests, a real MCP client and all 40 samples against a temporary database. Check `runtime/latest-eval.json` for strict outcomes, `runtime/availability.json` for catalogue evidence and `runtime/recovery.json` for separate follow-ups. The included [evaluation report](EVALUATION_REPORT.md) records the verified results.

No card, real order, GPU, external database or model key is needed. Use fictional addresses. The launcher does not publish anything.

## First minute

- The guest starts in Hyderabad with a ₹500 vegetarian profile. Tap the city to set **Bengaluru**, **Vegetarian**, **Peanut** and **₹500**. Leave coordinates blank. Save.
- Send “Order something spicy under ₹300 within 30 minutes, no peanuts.”
- Look for the ₹272 dosa, ETA 19 minutes. Expand the tool-call trace. Type “make it two” and check that the cart stays at one.
- Choose **Review order**, then **Yes, place order**. Watch the simulator or cancel before preparation begins.
- For another demo, switch to Hyderabad with a ₹700 budget. Type “add D0079”, “swap the paneer for something less spicy”, then “make it two”. Two D0076 servings total ₹686.

To keep history across sessions, use the account icon and create an account before ordering. The guest token is stored in the current browser tab. Signing in starts a separate cart. Preferences survive a sign-out on registered accounts.

## Troubleshooting

| Symptom | Action |
|---|---|
| Python is missing | In PowerShell, check `py -3.12 --version`. Install Python 3.12 x64 if needed. |
| The browser did not open | Copy the printed base URL into Chrome or Edge. Keep the console open. |
| Moved folder or broken environment | Stop the server. Rename only `.venv` to `.venv-old` and restart. The database lives in `runtime`. |
| No write access or path too long | Extract to a shorter path inside your user folder. |
| Port access denied | Run `py -3.12 launcher.py --port 9100`. The launcher searches up to 50 ports. |
| Microphone unavailable | Use typed input. Dictation depends on browser support and permission. It fills the text box for review. |
| Chat reports a connection problem | Check Orders and the cart before resending. Launch with START.bat and check that local loopback HTTP is available. |
| No matching dishes | Check city, open venues, diet, listed allergens, order limit, ETA and the existing cart. A cart holds one restaurant. |

Use the moon or sun to change themes. On phones, use the bottom bar for Explore, Orders, Cart and Account. The languages icon opens examples and dictation settings. Type “Suggest a meal combo” to review two dishes within your limit.

Read [README.md](README.md) for MCP clients, model setup and results. See [the walkthrough](INTERVIEW_QUESTIONS.md) for judge questions and [deployment](DEPLOYMENT.md) for the public submission steps.
