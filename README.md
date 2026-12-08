# 🏛️ MeiKural Sabha - Trust Through Transparency

<p align="center">
  Citizen-Verified Gram Sabha & Intelligent Panchayat Governance Platform
  <strong>மெய்க்குரல் சபா</strong><br/>
  <i>Every Voice Matters. Every Decision Counts.</i>
</p>

<p align="center">
  <a href="https://meikural-sabha.vercel.app/">
    <img src="https://img.shields.io/badge/LIVE%20PLATFORM-Visit%20MeiKural%20Sabha-16A34A?style=for-the-badge" />
  </a>
  <a href="https://github.com/thanishkaykb/MeiKural-Sabha">
    <img src="https://img.shields.io/badge/GITHUB-Repository-181717?style=for-the-badge&logo=github" />
  </a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Domain-Digital%20Governance-blue" />
  <img src="https://img.shields.io/badge/PAI%20Theme-8-orange" />
  <img src="https://img.shields.io/badge/Languages-12-purple" />
  <img src="https://img.shields.io/badge/Platform-PWA-informational" />
</p>

---

## 🌍 About the Project

**MeiKural Sabha** is an intelligent, multilingual, citizen-centric digital governance platform designed to transform how Gram Sabhas operate and how citizens participate in grassroots democracy.

Built around **PAI Theme 8 – Panchayat with Good Governance**, MeiKural Sabha brings together citizens, Panchayat officials, administrative processes, public information, and community welfare services into a unified digital ecosystem.

Traditional Gram Sabha operations often depend on manual attendance, fragmented records, limited public visibility, and administrative processes that make citizen participation difficult. MeiKural Sabha addresses these challenges through digital meeting management, citizen-verified attendance, tamper-evident resolutions, transparent financial information, grievance redressal, and intelligent data integration.

Beyond digitizing administrative workflows, the platform introduces a citizen-first approach to local governance, where people can participate in decisions, understand public information, access welfare resources, and engage with their Panchayats.

**MeiKural Sabha is built on one fundamental belief: grassroots democracy becomes stronger when governance is accessible, transparent, and accountable to the people.**

🔗 **Live Platform:** https://meikural-sabha.vercel.app/

---

## 🎯 The Problem We Address

Gram Sabhas are essential democratic institutions that enable citizens to participate in village-level decision-making. However, several challenges affect their effectiveness.

| Challenge | Existing Problem |
|---|---|
| Limited Participation | Citizens may not receive accessible information about meetings and decisions. |
| Manual Attendance | Paper-based attendance makes verification and record management difficult. |
| Lack of Transparency | Public access to resolutions, budgets, and development activities can be limited. |
| Weak Accountability | Tracking decisions and ensuring their integrity can be challenging. |
| Grievance Management | Citizens need a structured way to submit and monitor complaints. |
| Fragmented Information | Panchayat data and government development indicators are distributed across different sources. |
| Language Barriers | Language limitations prevent many citizens from accessing digital services comfortably. |
| Limited Health Accessibility | Rural communities need accessible health information and community healthcare resources. |

MeiKural Sabha addresses these gaps by bringing participation, transparency, verification, and accountability into one integrated platform.

---

# ✨ Key Features & Modules

## 1. 👥 Citizen Portal

A personalized digital gateway connecting residents with their respective Village Panchayats.

**Key Capabilities**

- Citizen registration and secure authentication.
- Panchayat selection and personalized dashboards.
- Access to Gram Sabha meeting announcements.
- Meeting agendas and available meeting information.
- Digital attendance check-in using meeting-specific room codes.
- Access to Panchayat resolutions and decision records.
- Visibility into available Panchayat budget information.
- Access to local development information.
- Digital grievance submission and tracking.
- Community health camp registration.
- Family member registration for eligible services.
- Personal account and profile management.

Citizens can also manage their selected Panchayat, making the platform adaptable to changing Panchayat associations.

## 2. 🏢 Panchayat Official Portal

A dedicated administrative portal for authorized Panchayat officials.

Unlike the citizen portal, official accounts are provisioned through administrative authorization.

**Key Capabilities**

- Panchayat-specific official authentication.
- Meeting scheduling and administration.
- Digital meeting room creation.
- Meeting-specific attendance code generation.
- Citizen attendance management.
- Sample attendance verification calls.
- AI-assisted meeting headcount.
- Digital meeting minutes.
- Resolution creation and management.
- Resolution integrity verification.
- Panchayat budget management.
- Grievance review and management.
- Health camp administration.
- Panchayat profile and information management.

Officials are restricted to their assigned Panchayat, supporting role-based administrative separation.

## 3. 🗓️ Smart Gram Sabha Management

Digitizes the complete operational workflow of Gram Sabha meetings.

**Meeting Management**
- Schedule and manage Gram Sabha meetings.
- Maintain meeting-specific information.
- Generate unique attendance room codes.
- Record meeting minutes.
- Document resolutions and decisions.
- Maintain digital meeting records.

**Quorum & Compliance Assistance**

The platform incorporates checks for applicable Tamil Nadu Gram Sabha requirements, including:

- Minimum attendance requirements based on Panchayat population.
- One-third women participation requirement.
- Mandatory seven-clear-day meeting notice period.

These checks assist officials in monitoring meeting compliance.

## 4. ✅ Citizen-Verified Attendance System

An attendance mechanism designed to improve the reliability and accountability of Gram Sabha participation records.

**How It Works**

1. The Panchayat official generates a meeting-specific room code.
2. Citizens enter the code to access the attendance check-in process.
3. Citizens provide their name as per Aadhaar.
4. Only the last four digits of Aadhaar are requested.
5. Citizens provide their mobile number and identify whose number it is.
6. Attendance submissions are recorded.
7. Officials conduct sample verification calls on the following day.
8. Officials update the verification outcome.

**Privacy & Security**

- Complete Aadhaar numbers are not collected.
- Only the last four digits are retained.
- Meeting-specific room codes rotate periodically.
- Verification outcomes are managed by authorized officials.

This approach combines digital participation with an additional administrative verification mechanism.

## 5. 📸 AI-Assisted Meeting Headcount

A computer vision-based feature designed to assist Panchayat officials in estimating meeting participation.

**Technology**
- YOLO11s object detection.
- ONNX model inference.
- CPU-based inference support.
- Image-based person detection.
- Face blurring in stored meeting photographs.

**Purpose**

- Assist officials in estimating meeting attendance.
- Provide an additional visual reference for meeting participation.
- Support quorum monitoring.
- Improve the efficiency of meeting documentation.

AI-based headcount is an assistance mechanism and does not replace individual citizen attendance verification.

## 6. 📜 Tamper-Evident Resolution Management

Panchayat decisions should remain transparent, traceable, and accountable.

MeiKural Sabha provides a digital resolution management system with cryptographic integrity verification.

**Key Capabilities**

- Digital resolution creation.
- Meeting-linked resolution records.
- Public access to available resolution information.
- SHA-256 hash-chain-based integrity protection.
- Detection of modifications to previously recorded resolutions.
- Recording of reasons associated with detected edits.
- Resolution history and traceability.

**Why Hash Chaining?**

Each record is cryptographically linked to its preceding record. This creates a tamper-evident history, making unauthorized modifications detectable.

The system strengthens the integrity of digital Panchayat decisions without claiming to be a public blockchain.

## 7. 💰 Panchayat Budget & Financial Transparency

Makes available Panchayat financial information more accessible to citizens.

**Key Capabilities**

- Digital budget records.
- Budget categorization.
- Recorded financial allocations.
- Available expenditure information.
- Citizen-facing financial visibility.
- Official-side budget management.

The objective is to improve financial awareness and encourage accountable public resource management.

## 8. 📢 Digital Grievance Redressal

A structured communication channel between citizens and Panchayat officials.

**Citizen Features**
- Submit local grievances.
- Describe issues affecting the community.
- Access previously submitted complaints.
- Monitor grievance status.
- Follow updates on grievance handling.

**Official Features**
- View submitted grievances.
- Review citizen complaints.
- Manage grievance records.
- Update handling status and information.

This module creates a centralized channel for local problem reporting and administrative follow-up.

## 9. 🏥 Community Health Camps

A community welfare module that connects residents with Panchayat-organized health initiatives.

**Key Capabilities**
- Health camp creation by authorized officials.
- Digital health camp information.
- Citizen registration for available camps.
- Family member registration.
- Centralized camp administration.

The module supports better coordination between local governance and community healthcare initiatives.

## 10. 🩺 Health ReportMate

### Your Health. Your Understanding.

Health ReportMate is an integrated AI-assisted health companion designed to make medical information understandable and accessible.

It helps citizens interpret medical reports, maintain family health information, monitor available health trends, and prepare for medical consultations.

**A. AI-Powered Medical Report Understanding**
- Upload medical reports in PDF format.
- Upload medical report photographs.
- Submit report text.
- Receive simplified explanations of medical findings.
- Understand complex medical terminology.
- Access explanations in 12 supported languages.

**B. Family Health Profiles**
- Maintain family health profiles.
- Organize individual family health information.
- Access available health records.

**C. Health Trends & Tracking**
- View recorded health information over time.
- Understand changes in available measurements.
- Monitor trends across stored reports.

**D. AI Health Assistant**
- Ask health-related questions.
- Receive simplified medical information.
- Interact through multilingual capabilities.

**E. Doctor Visit Preparation**
- Generate structured doctor visit summaries.
- Organize relevant medical information.
- Prepare important questions and details before consultations.

**F. Health Reminders**
- Appointment reminders.
- Medication reminders.
- Repeat-test reminders.

**G. Consent-Based Health Sharing**
- Share selected health information with doctors or health camps.
- Maintain citizen control over information sharing.
- Protect private health information from unauthorized access.

**Health Data Privacy**

- Encrypted health records.
- Citizen-controlled health information.
- Separation between Panchayat administration and private health records.
- Dedicated encryption key configuration.

Health ReportMate is intended to support health awareness and understanding, not replace professional medical diagnosis or treatment.

## 11. 👩 Women's Empowerment & Welfare

A dedicated resource section connecting women with government welfare schemes, support initiatives, and emergency assistance.

**Integrated Resources**

- Kalaignar Magalir Urimai Thogai (KMUT).
- Pudhumai Penn.
- Pradhan Mantri Matru Vandana Yojana (PMMVY).
- Lakhpati Didi.
- Mission Shakti.

**Emergency Helplines**

| Number | Service |
|---|---|
| 181 | Women Helpline |
| 112 | Emergency Response Support |

The section provides access to relevant scheme information and official resources, helping women discover available support initiatives.

## 12. 📊 Panchayat Advancement Index (PAI) Intelligence

One of the platform's central components is its integration with official Panchayat Advancement Index datasets.

MeiKural Sabha uses PAI information to make Panchayat-level development indicators more accessible.

**Data Coverage**

| Administrative Level | Coverage |
|---|---:|
| State | Tamil Nadu |
| Districts | 37 |
| Blocks | 388 |
| Village Panchayats | 12,525 |

**Supported Datasets**
- Panchayat Advancement Index 2.0 (2023–24).
- Panchayat Advancement Index 1.0 (2022–23).
- Panchayat-level development scores.
- Available PAI indicators.

**PAI Data Management**
- Official data sourced from the Ministry of Panchayati Raj.
- Dedicated data-fetching utilities.
- Dataset processing and bundling.
- Backend data-loading mechanisms.
- Panchayat-level information retrieval.

**Panchayat Information Management**

The platform also accommodates Panchayat-maintained information such as:

- Panchayat Head / Special Officer.
- Panchayat Secretary.
- Contact details.
- Population.
- Ward information.
- Local Government Directory (LGD) codes.

Information unavailable through official datasets is maintained through Panchayat-provided records rather than fabricated values.

This distinction helps preserve the reliability of information presented to citizens.

## 13. 🌐 12-Language Multilingual Accessibility

Digital governance should not be restricted by language.

MeiKural Sabha incorporates multilingual accessibility to make Panchayat information and citizen services more inclusive.

**Key Capabilities**
- Support for 12 languages.
- Multilingual interface.
- Language selection.
- Localized citizen-facing information.
- Multilingual health report explanations.
- Language accessibility across relevant platform modules.
- Right-to-left interface support where applicable.
- Adjustable text size.
- High-contrast display options.

The multilingual approach helps bridge communication gaps and makes digital governance more accessible to diverse communities.

## 14. 📱 Progressive Web Application (PWA)

MeiKural Sabha is designed as an installable web application, providing an app-like experience across compatible devices.

**Key Capabilities**
- Progressive Web App support.
- Add to Home Screen functionality.
- Mobile-friendly interface.
- QR-based installation access.
- Application-style navigation.
- Offline access to supported cached resources.

This approach improves accessibility without requiring a traditional application-store installation.

---

# 🔐 Security, Privacy & Data Integrity

Security is incorporated throughout the platform's authentication, administrative workflows, attendance management, and health information services.

| Security Component | Implementation |
|---|---|
| Password Security | Scrypt password hashing |
| Session Management | HttpOnly and SameSite=Strict cookies |
| Session Storage | Session hashes |
| CSRF Protection | CSRF header validation |
| Login Protection | Lockout after five incorrect attempts |
| Rate Limiting | Request rate restrictions |
| Attendance Security | Rotating meeting room codes |
| Aadhaar Privacy | Only the last four digits retained |
| Image Privacy | Face blurring in stored photographs |
| Resolution Integrity | SHA-256 hash chaining |
| File Validation | Content-based file verification |
| Health Privacy | Encrypted health records |
| Access Control | Separate citizen and official authentication |

**Our Security Principle:** Digital participation should strengthen citizen trust without compromising personal privacy.

---

# 🧰 Technology Stack

MeiKural Sabha combines modern web technologies, backend services, database systems, artificial intelligence, and external integrations.

| Layer | Technologies |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| Database | PostgreSQL, SQLite |
| Production Database | Neon PostgreSQL |
| Machine Learning | YOLO11s |
| Model Inference | ONNX Runtime |
| Cryptographic Integrity | SHA-256 |
| Password Security | Scrypt |
| Health Encryption | Fernet |
| AI Integration | Google Gemini API |
| Language & Voice Services | Sarvam AI API |
| Notifications | Twilio |
| Email Delivery | Resend |
| Deployment | Vercel, Render |
| Application Delivery | Progressive Web App |

---

# 🏗️ System Architecture

The platform follows a modular architecture that separates citizen-facing interfaces, administrative services, backend processing, database operations, and external integrations.

```text
                   MEIKURAL SABHA
                          |
             +------------+------------+
             |                         |
             v                         v
       CITIZEN PORTAL           OFFICIAL PORTAL
             |                         |
             +------------+------------+
                          |
                          v
                 AUTHENTICATION
                 & ACCESS CONTROL
                          |
                          v
                  FASTAPI BACKEND
                          |
        +-----------------+-----------------+
        |                 |                 |
        v                 v                 v
   GRAM SABHA         GOVERNANCE         COMMUNITY
    SERVICES           SERVICES           SERVICES
        |                 |                 |
        v                 v                 v
   Meetings          Resolutions       Health Camps
   Attendance        Budgets           Health ReportMate
   Headcount         Grievances        Women's Welfare
        |                 |                 |
        +-----------------+-----------------+
                          |
                          v
                  DATA MANAGEMENT
                          |
             +------------+------------+
             |            |            |
             v            v            v
         PostgreSQL    PAI DATA     ML SERVICES
         / SQLite      DATASETS     YOLO11s
             |            |            |
             +------------+------------+
                          |
                          v
                 EXTERNAL INTEGRATIONS
                          |
              +-----------+-----------+
              |           |           |
              v           v           v
            Gemini     Sarvam AI    Twilio
```

---

# 📁 Project Structure

```text
MeiKural-Sabha/
│
├── api/
│   └── API integration
│
├── backend/
│   ├── main.py
│   ├── data/
│   │   └── PAI datasets
│   └── models/
│       └── person_detector.onnx
│
├── docs/
│   └── Project documentation
│
├── frontend_src/
│   └── Frontend source files
│
├── public/
│   └── Static assets and PWA resources
│
├── tests/
│   └── Automated test suite
│
├── tools/
│   ├── PAI data fetching utilities
│   ├── PAI data bundling utilities
│   └── Model building utilities
│
├── app.py
├── build_frontend.py
├── requirements.txt
├── pyproject.toml
├── render.yaml
├── vercel.json
├── run.bat
└── run.sh
```

---

# 🌱 Alignment with Sustainable Development Goals

MeiKural Sabha contributes to the United Nations Sustainable Development Goals through inclusive governance, public participation, community healthcare, and digital accessibility.

### 🎯 Primary SDG

**SDG 16 – Peace, Justice and Strong Institutions**

- Strengthening transparent local governance.
- Encouraging participatory decision-making.
- Improving accountability in Panchayat administration.
- Supporting traceable public resolutions.
- Improving access to grievance redressal.

### Supporting SDGs

**SDG 3 – Good Health and Well-being**
- Medical report understanding.
- Community health camp coordination.
- Health awareness and reminders.

**SDG 5 – Gender Equality**
- Women's welfare resources.
- Access to government schemes.
- Support for monitoring women's participation in Gram Sabha meetings.

**SDG 10 – Reduced Inequalities**
- 12-language accessibility.
- Inclusive digital services.
- Improved access to public information.

**SDG 11 – Sustainable Cities and Communities**
- Community participation.
- Local administrative coordination.
- Transparent development information.

---

# 🚀 Future Scope

MeiKural Sabha is designed with the potential to expand into a more comprehensive digital governance ecosystem.

Potential future enhancements include:

- Voice-based citizen interaction across supported languages.
- Advanced Panchayat performance analytics.
- AI-assisted identification of development gaps.
- Enhanced monitoring of Panchayat development works.
- Advanced public budget visualizations.
- Citizen feedback and participation analytics.
- Deeper interoperability with official government platforms.
- Expanded digital accessibility for senior citizens and differently-abled citizens.

---

# 🌟 Expected Impact

MeiKural Sabha aims to create measurable improvements in grassroots governance.

| Focus Area | Intended Impact |
|---|---|
| Citizen Participation | Easier access to Gram Sabha activities |
| Transparency | Greater visibility into Panchayat decisions |
| Accountability | Traceable and tamper-evident resolution records |
| Administration | Digitized meeting and grievance workflows |
| Financial Awareness | Improved access to Panchayat budget information |
| Inclusivity | Multilingual access for diverse communities |
| Community Welfare | Integrated health and women's welfare resources |
| Data-Driven Governance | Accessible PAI development indicators |

---

# ⚖️ Disclaimer

MeiKural Sabha is an independently developed citizen-focused digital governance platform intended to support transparency, accessibility, and participation in Gram Sabha and Panchayat administration.

It is not affiliated with, endorsed by, or officially operated by the Government of India or the Government of Tamil Nadu.

PAI information is based on publicly available government datasets. Panchayat-maintained information depends on the records provided by the respective Panchayats.

Health ReportMate is an informational support tool and is not a substitute for professional medical advice, diagnosis, or treatment.

---

# 👩‍💻 Contributors

Built with the vision of making grassroots governance more accessible, transparent, and accountable.

| Contributor | Role |
|---|---|
| **Thanishka Yogesh** | Project Contributor |
| **Nithish Kumar S** | Project Contributor |
| **Kartikeyan A** | Project Contributor |

---

# 💛 Our Vision

> A Gram Sabha where every citizen has a voice, every decision has a record, and every Panchayat is accountable to its people.

**MeiKural Sabha**

*மக்களின் குரல். மக்களுக்கான ஆட்சி.*

**The People's Voice. The People's Governance.**

<p align="center">
  Made with ❤️ for inclusive, transparent and accountable grassroots democracy.
</p>

<p align="center">
  <a href="https://meikural-sabha.vercel.app/">Explore MeiKural Sabha</a>
  &nbsp; • &nbsp;
  <a href="https://github.com/thanishkaykb/MeiKural-Sabha">View Source Code</a>
</p>
