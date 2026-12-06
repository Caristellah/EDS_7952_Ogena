# EDS_7952_Ogena: NPK Synergy Ratios (AGR-03)

Flask research dashboard continuing Laboratory Activity 10.

## Dataset
- Name: Crop Recommendation Dataset (Atharva Ingle)
- URL: https://www.kaggle.com/datasets/atharvaingle/crop-recommendation-dataset
- License: [copy it from the Kaggle page]
- Variables: N, P, K (reported index, units unspecified), temperature (C), humidity (%), ph, rainfall (mm), label (crop)
- Unique filter: crops in Pulses (7) or Fruit crops (10)
- Place Crop_recommendation.csv in the data/ folder before running the analysis.

## Retained from Activity 10 / New
- Retained: Flask structure, User model, RegisterForm and LoginForm, password hashing, Flask-Login, base.html, instance/app.db.
- New: .env secret key, CSRF-protected POST logout, animated auth pages, analysis/ pipeline, protected dashboard, dataset view, protected output downloads.

## Setup
1. python -m venv venv
2. venv\Scripts\activate
3. pip install -r requirements.txt
4. Copy .env.example to .env and set SECRET_KEY. Generate one with:
   python -c "import secrets; print(secrets.token_hex(32))"
5. The empty account database is created automatically at instance/app.db on first run.

## Run
1. python app.py
2. Open http://127.0.0.1:5000
3. Sign up, then sign in.
4. Press "Run Analysis" on the dashboard to regenerate all outputs.
5. Use Play / Pause on the two animations.

## Known limitations
- The dataset has no timestamps, so animations use crop and cumulative-observation frames, not time.
- N:P, N:K and P:K are derived ratios, not measured values.
- The dataset appears curated rather than field-measured, so results describe this dataset only.