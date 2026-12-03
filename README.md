# PS5 Pro stock checker

Checks PlayStation Direct, Walmart, Lenovo and GameStop for the PS5 Pro every 10 minutes using GitHub Actions. When one is in stock at $950 or less, it sends a push notification through the ntfy app. It never buys anything.

- The ntfy topic is stored as the repository secret `NTFY_TOPIC`, so it isn't visible in this public repo.
- To run a check by hand, open the **Actions** tab, choose **Check PS5 Pro stock**, and click **Run workflow**.
- To stop the checks, open **Actions → Check PS5 Pro stock**, click the **…** menu, and choose **Disable workflow**.
- GitHub turns off scheduled jobs in a repo that has had no activity for 60 days.
- To run it on your own computer instead: `NTFY_TOPIC=your-topic python3 ps5_stock_checker.py`
