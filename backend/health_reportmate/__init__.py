"""Health ReportMate – "Your Health, Your Understanding".

The ReportMate medical report analyser (rule-based clinical NLP, 12 Indian languages, report-aware assistant,
family profiles, appointments and reminders) integrated into MeiKural Sabha as an isolated FastAPI module.

* Authentication: the existing MeiKural Sabha citizen session (no second login).
* Storage: isolated hr_* tables in the same SQLite / PostgreSQL database, every medical field Fernet-encrypted.
* Access: every account (citizen, official or administrator) reaches only its own records and family members;
  nobody, including officials and administrators, can open another person's records;
  sharing with a health professional happens only through an explicit, time-limited, PIN-protected consent link.
"""
