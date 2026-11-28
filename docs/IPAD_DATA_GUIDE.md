# What you can do on your iPad to unlock real data (in order of value)

Everything below is safe: nothing here asks for passwords or trading credentials in chat. Do them in this order; each one is independent.

## 1. FXCM EURUSD (2 minutes, highest value, no download)
FXCM publishes free EURUSD candles (2012 → today) "for personal use under our EULA", and it is the **same feed as your TradingView `FXCM:EURUSD`**. I cannot read the EULA (their site blocks automated readers), so **you** need to check it:
1. In Safari open **https://www.fxcm.com/uk/forms/eula/** and look for any clause about *market data*, *redistribution*, *automated tools* or *third parties*.
2. Reply to me with one line: **"FXCM EULA OK for EURUSD candles"** (or paste the clause that worries you). I then download ~13 years of weekly files (about 90 MB, git-ignored, never shared) with `tools/fetch_fxcm.py` and start the preliminary EURUSD tournament.

## 2. OANDA practice account (15 minutes) — gives gold + Nasdaq + a second EURUSD feed
OANDA lets a free practice account download historical bid/ask candles (back to 2005) through its documented API.
1. Safari → **https://www.oanda.com** → choose your country → **Try a free demo** (fxTrade Practice). Not available in "OANDA Global Markets" or "OANDA TMS Brokers" divisions; if the site offers only those for your country, tell me.
2. After logging in, check that your practice platform lists **XAU/USD**, **NAS100/USD** (Nasdaq 100) and **EUR/USD**. (Some regions/US accounts have no index/metal CFDs — tell me which are missing.)
3. In the account hub open **My Services → Manage API Access** (name may differ), read the API licence, then **Generate** a personal access token for the *practice* environment.
4. **Do not paste the token in chat.** Tell me **"OANDA token ready"**; I will open a secure form on your screen where you paste it once. The token is stored only as an encrypted network credential for this session's environment and I never see its value. (You can revoke it in the same OANDA page whenever you like.)
Please also read OANDA's terms of use link at the bottom of their developer pages and tell me if they forbid analysing the data with tools or storing it privately.

## 3. HistData gold / Nasdaq (optional; permission needed first)
Free M1 files exist for XAU/USD (2009+), NSX/USD = Nasdaq 100 (2010+), EUR/USD (2000+); timestamps are fixed EST (no daylight saving), no volume.
* **I will not process HistData files until HistData confirms it is allowed.** Use the **Support** link on https://www.histdata.com and send this (copy/paste): *"Hello, I downloaded your free M1 files for personal back-testing research. May I process them with a cloud-based analysis tool I use for my own private research (no redistribution, no sale, no sharing)? Please confirm in writing. Thank you."* Keep the reply and send me its text.
* Only after a yes: on https://www.histdata.com/download-free-forex-data/ choose **Generic ASCII → M1 (1 Minute Bar) Data → XAU/USD → 2024** (one ZIP per year; earlier years are separate ZIPs), tap the download link, then the "Back" link. Repeat per year/instrument you want (2018–2024 is enough). I will tell you how to hand the ZIPs over (never a public link).

## 4. Dukascopy (optional, low priority)
Their terms forbid automated access and allow downloads only "for your own personal, non-commercial use" (not "transfer … to any other person or entity"). The web widget ("Historical data export", https://www.dukascopy.com/api/data/get/historical-data-export) exports one instrument/period at a time, which is very slow for years of data. Only worth doing after written permission: *"May I upload data I downloaded for my personal research into a private cloud analysis tool (no redistribution)? Please confirm in writing."* I have not accessed any Dukascopy data endpoint and will not use the paid/Requester-Pays route.

## What I will NOT do
Scrape any site, use a data route that needs payment, ask for your FundingPips or broker login, upload anything to a public place, or call anything from third-party data "FundingPips validated".
