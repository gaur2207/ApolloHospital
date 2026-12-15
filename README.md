# Apollo Appointments Dashboard (Streamlit)

## Run karne ka tareeka
```bash
pip install -r requirements.txt
streamlit run app.py
```
Browser me http://localhost:8501 khulega.

## Folder structure
- `app.py` : poora dashboard
- `data/` : apollo_appointments_fact.csv, apollo_doctors_dim.csv
- `.streamlit/config.toml` : theme
- `requirements.txt` : libraries

## Tabs
1. Business Overview
2. No-Show Analysis
3. Reminder & Engagement
4. Patient Segmentation
5. Financial Performance
6. Doctor Utilisation & Service Quality

Sidebar ke filters (Year, City, Specialty, Appointment Type) saare tabs par lagte hain.
