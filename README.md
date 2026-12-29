# RANJAN TRADE DESK — Free Auto-Updating NSE Website

Har roz shaam **4:00 PM IST** (Monday–Friday, market close ke baad) **GitHub Actions** automatically `scripts/fetch_daily_data.py` run karta hai, real NSE liquid stocks scan karke **Top 10 Support + Top 10 Breakout** aur fresh **Indian Market News** `data/market_data.json` mein save karta hai—aur aapki website bina kisi paisa ya manual upload ke apne-aap update ho jaati hai!

## 5-Minute Free Setup Guide (GitHub Pages ya Vercel)

1. **GitHub par naya free repo banayein:**
   - [github.com](https://github.com) par login karein → **New Repository** → naam rakhein `ranjan-trade-desk` (Public) → **Create repository**.
2. **Zip ki saari files upload karein:**
   - Is zip ko unzip karein aur andar ki saari files (`index.html`, `requirements.txt`, `vercel.json`, `scripts/`, `data/`, `.github/`) apne repo mein upload/commit kar dein.
3. **GitHub Actions permission on karein:**
   - Repo mein **Settings → Actions → General → Workflow permissions** → **Read and write permissions** select karke **Save** karein.
4. **Pehla live scan run karein:**
   - Repo ke **Actions** tab mein jayein → **Daily NSE Swing Scan & News Update** → **Run workflow** button dabayein (1 minute mein `data/market_data.json` live NSE data se update ho jayega).
5. **Website live karein (Free Hosting — koi bhi 1 chunein):**
   - **Option A (GitHub Pages):** Repo **Settings → Pages → Branch: `main` / `/ (root)` → Save**. 1 minute mein aapka link `https://<username>.github.io/ranjan-trade-desk/` live ho jayega!
   - **Option B (Vercel):** [vercel.com](https://vercel.com) par GitHub se login karein → **Add New Project** → `ranjan-trade-desk` import → **Deploy**. Har roz jab GitHub Action JSON update karega, Vercel apne-aap latest data dikha dega!
