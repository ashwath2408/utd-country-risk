# UTD Country Risk Lookup

A single page (`index.html`) where a traveler picks a country and sees its full
risk and safety report: risk level, safety index, overview, safety and security
risks with recommended precautions, health, vaccinations, visa and entry rules,
emergency contacts, scams, etiquette and advice by traveler profile.

Data: AdvisoryAtlas API (credited in plain text at the bottom of the page).

## How it works

- `update_data.py` runs once a day, calls the API with your key, and saves the
  results into `data/`. The key is only used by this script, never in the page.
- `index.html` only reads the files in `data/`, so it needs no key and loads fast.

## Setup on GitHub (free)

1. Create a new repository (e.g. `utd-country-risk`) and upload everything in
   this folder, including the hidden `.github` folder.
2. **Settings → Secrets and variables → Actions → New repository secret**
   Name: `AA_API_KEY`, value: your AdvisoryAtlas API key.
3. **Settings → Pages**: Source "Deploy from a branch", branch `main`, folder `/ (root)`.
4. **Actions tab → Update country data → Run workflow** to fill in every country
   the first time. Each run refreshes 90 countries (oldest first, the free plan allows
   about 100 requests a day), so all countries are refreshed every 3 days; risk levels in the dropdown list refresh daily.
   To change that number, add a repository variable `MAX_PER_RUN`.
5. Your page is at `https://<your-username>.github.io/utd-country-risk/`.
   Link to it from https://ie.utdallas.edu/rs/assess-risks/.
   You can link straight to a country: `.../?country=jordan`.

## Preview on your Mac

    cd path/to/this/folder
    python3 -m http.server 8000

then open http://localhost:8000 (opening the file directly will not load data).
