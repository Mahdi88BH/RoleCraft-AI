--
-- PostgreSQL database dump
--

\restrict 14770J50NSagOx2kIjV1Bt1sAxfwabnRz9NppM2igAFgZWTUb6NBqeXrg76ELHS

-- Dumped from database version 15.20
-- Dumped by pg_dump version 15.20

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: cv_sessions; Type: TABLE; Schema: public; Owner: cvuser
--

CREATE TABLE public.cv_sessions (
    id integer NOT NULL,
    created_at timestamp without time zone DEFAULT now(),
    original_filename text,
    raw_cv_text text,
    job_description text,
    structured_cv jsonb,
    job_analysis jsonb,
    rebuilt_cv text,
    ats_output text,
    status text
);


ALTER TABLE public.cv_sessions OWNER TO cvuser;

--
-- Name: cv_sessions_id_seq; Type: SEQUENCE; Schema: public; Owner: cvuser
--

CREATE SEQUENCE public.cv_sessions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER TABLE public.cv_sessions_id_seq OWNER TO cvuser;

--
-- Name: cv_sessions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: cvuser
--

ALTER SEQUENCE public.cv_sessions_id_seq OWNED BY public.cv_sessions.id;


--
-- Name: cv_sessions id; Type: DEFAULT; Schema: public; Owner: cvuser
--

ALTER TABLE ONLY public.cv_sessions ALTER COLUMN id SET DEFAULT nextval('public.cv_sessions_id_seq'::regclass);


--
-- Data for Name: cv_sessions; Type: TABLE DATA; Schema: public; Owner: cvuser
--

COPY public.cv_sessions (id, created_at, original_filename, raw_cv_text, job_description, structured_cv, job_analysis, rebuilt_cv, ats_output, status) FROM stdin;
1	2026-12-04 07:23:12.234318	CV_Elmahdi_Bahadia-2.pdf	Elmahdi Bahadia\nData Scientist & Machine Learning Engineer\nÉtudiant en Master en Analyse des Données & IA, je recherche un stage PFE en Data Science, ML ou Data Engineering. J'opère sur\nla conception de pipelines scalables (Medallion, PySpark, kaa), l'architecture d'IA avancée (LLMs, RAG, multi-agents) et le\ndéploiement applicatif (FastAPI, Docker). Prêt à transformer vos déﬁs Data complexes en solutions hautes perfomance.\nMaster d’Excellence, Faculté des Sciences d'Agadir — Agadir, Maroc Depuis 2025\nen Analytique des Données et Intelligence Artiﬁcielle\nLicence d’Excellence, Faculté des Sciences d'Agadir — Agadir, Maroc De sept. 2024 à juin 2025\nen Analytique des Données et Intelligence Artiﬁcielle\nDiplôme Universitaire de Technologie, École Supérieure de Technologie — Essaouira, Maroc De sept. 2022 à mars 2024\nen Informatique Décisionnelle et Science de Données\nStagiaire Développeur IA & Vision par Ordinateur, WibiTech — Agadir, Maroc D'avr. 2024 à juin 2024\nArchitecture Full-Stack & Temps Réel : Développement d'une plateforme (React, FastAPI) pour le traitement ﬂuide de ﬂux visuels.\nDeep Learning Edge (TensorFlow.js) : Exécution côté client de modules de vision par ordinateur (âge, genre, expressions).\nIngénierie API REST : Conception d'APIs robustes pour la gestion de galerie d'images et la télémetrie des données.\nStagiaire Développeur d'Applications Mobiles, Ayour Concept — Agadir, Maroc De juin 2023 à août 2023\nMobile Cross-Platform : Développement d'une application e-commerce iOS/Android sous Flutter & Dart.\nIntégration API RESTful : Connexion des services dédié à la taxation et la gestion dynamique des produits en temps réel.\nSécurité & Backend (Firebase) : Intégration de Firebase pour l'authentiﬁcation sécurisée et la gestion des données.\nNexus AI — Plateforme d'IA Générative Multi-Agents pour l'Éducation\nConception d'une plateforme d'IA Générative à agents autonomes (LangChain, LangGraph) sur architecture Django/FastAPI. Le\nsystème automatise la correction académique (évaluation par barème, détection d'erreurs, appréciations) et fournit aux étudiants un\nmodule interactif de génération de résolutions guidées.\nAegisOps — Plateforme AIOps de Surveillance et d'Auto-Correction\nDéveloppement d'une plateforme de microservices dédiée à la télémétrie en temps réel et à la détection d'anomalies par Deep\nLearning, communiquant via gRPC. Le système intègre une brique d'auto-correction pilotée par des agents autonomes capables de\ngénérer, valider et appliquer en toute sécurité des correctifs d'infrastructure au sein d'environnements isolés.\nCoreQuery — Moteur de Recherche Intelligent & Multi-Agents (Deep Search)\nDéveloppement d'un moteur de recherche avancé propulsé par des agents autonomes et des techniques sophistiquées de prompt\nengineering, spécialisé dans la recherche approfondie et l'exploration exhaustive de thématiques complexes sous tous leurs angles. La\nplateforme orchestre des requêtes multi-sources et synthétise l'information pour générer automatiquement des rapports d'analyse\nstructurés, détaillés et exploitables.\nComptoir-DWH — Entrepôt de Données & Architecture Medallion\nConception et mise en œuvre d'un pipeline de données de bout en bout structurant un entrepôt de données selon l'architecture\nMedallion, alimenté par des scripts SQL sous Microsoft SQL Server. Le projet intègre également des tableaux de bord analytiques\nainsi que des traitements de Data Mining et de Machine Learning exécutés à l'aide de PySpark sur la plateforme Databricks.\nLangages de Programmation : Python, C/C++, JavaScript, Go, PHP, SQL.\nIntelligence Artiﬁcielle & Data Science : IA Générative, Machine Learning, Deep Learning, Vision par Ordinateur, NLP, LLMs,\nFine-Tuning, RAG, Systems Multi-Agents, Prompt Engineering, LangChain, LangGraph, PyTorch, TensorFlow, Scikit-Learn, Hugging\nFace, MLOps.\nData Engineering & Big Data : Apache Spark, PySpark, Apache Airﬂow, Apache NiFi, Kaa, Databricks, Delta Lake, Apache\nIceberg, Apache Hudi, Talend, ETL / ELT, modélisation des données (Data Warehouse, Data Lake, Lakehouse, Architecture\nMedallion).\nDéveloppement Full-Stack & Mobile : FastAPI, Django, React, Flutter, REST APIs, gRPC.\nBases de données & Search : PostgreSQL, MySQL, SQL Server, Oracle Database, MongoDB, Elasticsearch.\nVisualisation de données & BI : Power BI, Tableau, Matplotlib, Seaborn, Apache Superset.\nDevOps, Cloud & Outils : Docker, Kubernetes, Podman, Linux Administration, Microsoft Azure, Git, GitHub.\nLangues : Arabe, Français, Anglais.\nEthical Hacker — Cisco Networking Academy\nRelational Database Certiﬁcation — freeCodeCamp\nelmahdibahadia@gmail.com • Casablanca, Maroc • linkedin : www.linkedin.com/in/elmahdi-bahadia • 0707-885628\nDiplômes et Formations\nExpériences professionnelles\nProjets représentatifs\nCompétences\nFormations complémentaires	We are looking for a detail-oriented Data Analyst to turn complex raw datasets into clear, actionable business insights. You will partner closely with product, engineering, and operations teams to track key performance indicators (KPIs), build automated dashboards, and uncover trends that drive strategic decisions.	{"name": "Elmahdi Bahadia", "email": "elmahdibahadia@gmail.com", "phone": "0707-885628", "skills": ["Python", "C/C++", "JavaScript", "Go", "PHP", "SQL", "IA Générative", "Machine Learning", "Deep Learning", "Vision par Ordinateur", "NLP", "LLMs", "Fine-Tuning", "RAG", "Systems Multi-Agents", "Prompt Engineering", "LangChain", "LangGraph", "PyTorch", "TensorFlow", "Scikit-Learn", "Hugging Face", "MLOps", "Apache Spark", "PySpark", "Apache Airflow", "Apache NiFi", "Kaïa", "Databricks", "Delta Lake", "Apache Iceberg", "Apache Hudi", "Talend", "ETL / ELT", "Data Warehouse", "Data Lake", "Lakehouse", "Architecture Medallion", "FastAPI", "Django", "React", "Flutter", "REST APIs", "gRPC", "PostgreSQL", "MySQL", "SQL Server", "Oracle Database", "MongoDB", "Elasticsearch", "Power BI", "Tableau", "Matplotlib", "Seaborn", "Apache Superset", "Docker", "Kubernetes", "Podman", "Linux Administration", "Microsoft Azure", "Git", "GitHub", "Arabe", "Français", "Anglais"], "summary": "Étudiant en Master en Analyse des Données & IA, je recherche un stage PFE en Data Science, ML ou Data Engineering. J'opère sur la conception de pipelines scalables (Medallion, PySpark, Kaïa), l'architecture d'IA avancée (LLMs, RAG, multi-agents) et le déploiement applicatif (FastAPI, Docker). Prêt à transformer vos défis Data complexes en solutions hautes performances.", "location": "", "education": [{"dates": "Depuis 2025", "degree": "Master d’Excellence", "details": "", "institution": "Faculté des Sciences d'Agadir"}, {"dates": "Sept. 2024 – Juin 2025", "degree": "Licence d’Excellence", "details": "", "institution": "Faculté des Sciences d'Agadir"}, {"dates": "Sept. 2022 – Mars 2024", "degree": "Diplôme Universitaire de Technologie", "details": "", "institution": "École Supérieure de Technologie"}], "certifications": ["Ethical Hacker — Cisco Networking Academy", "Relational Database Certification — freeCodeCamp"], "work_experience": [{"dates": "Avril 2024 – Juin 2024", "title": "Stagiaire Développeur IA & Vision par Ordinateur", "company": "WibiTech", "bullet_points": []}, {"dates": "Juin 2023 – Août 2023", "title": "Stagiaire Développeur d'Applications Mobiles", "company": "Ayour Concept", "bullet_points": []}]}	{"keywords": ["Data Analyst", "raw datasets", "KPIs", "dashboards", "trends", "product", "engineering", "operations"], "seniority": "", "key_requirements": ["detail-oriented", "Data Analyst", "turn complex raw datasets into actionable insights", "partner with product, engineering, operations", "track KPIs", "build automated dashboards", "uncover trends"], "must_have_skills": ["data analysis", "KPI tracking", "dashboard building", "trend analysis", "cross-functional collaboration"], "responsibilities": ["turn raw datasets into actionable insights", "partner with product, engineering, operations teams", "track key performance indicators", "build automated dashboards", "uncover trends that drive decisions"]}	{"name": "Elmahdi Bahadia", "email": "elmahdibahadia@gmail.com", "phone": "0707-885628", "location": "", "summary": "Étudiant en Master en Analyse des Données & IA, je recherche un stage PFE en Data Science, ML ou Data Engineering. J'opère sur la conception de pipelines scalables (Medallion, PySpark, Kaïa), l'architecture d'IA avancée (LLMs, RAG, multi-agents) et le déploiement applicatif (FastAPI, Docker). Prêt à transformer vos défis Data complexes en solutions hautes performances.", "work_experience": [{"title": "Stagiaire Développeur IA & Vision par Ordinateur", "company": "WibiTech", "dates": "Avril 2024 – Juin 2024", "bullet_points": []}, {"title": "Stagiaire Développeur d'Applications Mobiles", "company": "Ayour Concept", "dates": "Juin 2023 – Août 2023", "bullet_points": []}], "education": [{"degree": "Master d’Excellence", "institution": "Faculté des Sciences d'Agadir", "dates": "Depuis 2025", "details": ""}, {"degree": "Licence d’Excellence", "institution": "Faculté des Sciences d'Agadir", "dates": "Sept. 2024 – Juin 2025", "details": ""}, {"degree": "Diplôme Universitaire de Technologie", "institution": "École Supérieure de Technologie", "dates": "Sept. 2022 – Mars 2024", "details": ""}], "skills": ["Python", "C/C++", "JavaScript", "Go", "PHP", "SQL", "IA Générative", "Machine Learning", "Deep Learning", "Vision par Ordinateur", "NLP", "LLMs", "Fine-Tuning", "RAG", "Systems Multi-Agents", "Prompt Engineering", "LangChain", "LangGraph", "PyTorch", "TensorFlow", "Scikit-Learn", "Hugging Face", "MLOps", "Apache Spark", "PySpark", "Apache Airflow", "Apache NiFi", "Kaïa", "Databricks", "Delta Lake", "Apache Iceberg", "Apache Hudi", "Talend", "ETL / ELT", "Data Warehouse", "Data Lake", "Lakehouse", "Architecture Medallion", "FastAPI", "Django", "React", "Flutter", "REST APIs", "gRPC", "PostgreSQL", "MySQL", "SQL Server", "Oracle Database", "MongoDB", "Elasticsearch", "Power BI", "Tableau", "Matplotlib", "Seaborn", "Apache Superset", "Docker", "Kubernetes", "Podman", "Linux Administration", "Microsoft Azure", "Git", "GitHub", "Arabe", "Français", "Anglais"], "certifications": ["Ethical Hacker — Cisco Networking Academy", "Relational Database Certification — freeCodeCamp"]}	Elmahdi Bahadia\nelmahdibahadia@gmail.com | 0707-885628\n\nProfessional Summary\nÉtudiant en Master en Analyse des Données & IA, je recherche un stage PFE en Data Science, ML ou Data Engineering. J'opère sur la conception de pipelines scalables (Medallion, PySpark, Kaïa), l'architecture d'IA avancée (LLMs, RAG, multi-agents) et le déploiement applicatif (FastAPI, Docker). Prêt à transformer vos défis Data complexes en solutions hautes performances.\n\nWork Experience\nStagiaire Développeur IA & Vision par Ordinateur — WibiTech (Avril 2024 – Juin 2024)\n\nStagiaire Développeur d'Applications Mobiles — Ayour Concept (Juin 2023 – Août 2023)\n\nEducation\nMaster d’Excellence — Faculté des Sciences d'Agadir (Depuis 2025)\n\nLicence d’Excellence — Faculté des Sciences d'Agadir (Sept. 2024 – Juin 2025)\n\nDiplôme Universitaire de Technologie — École Supérieure de Technologie (Sept. 2022 – Mars 2024)\n\nSkills\nPython, C/C++, JavaScript, Go, PHP, SQL, IA Générative, Machine Learning, Deep Learning, Vision par Ordinateur, NLP, LLMs, Fine-Tuning, RAG, Systems Multi-Agents, Prompt Engineering, LangChain, LangGraph, PyTorch, TensorFlow, Scikit-Learn, Hugging Face, MLOps, Apache Spark, PySpark, Apache Airflow, Apache NiFi, Kaïa, Databricks, Delta Lake, Apache Iceberg, Apache Hudi, Talend, ETL / ELT, Data Warehouse, Data Lake, Lakehouse, Architecture Medallion, FastAPI, Django, React, Flutter, REST APIs, gRPC, PostgreSQL, MySQL, SQL Server, Oracle Database, MongoDB, Elasticsearch, Power BI, Tableau, Matplotlib, Seaborn, Apache Superset, Docker, Kubernetes, Podman, Linux Administration, Microsoft Azure, Git, GitHub, Arabe, Français, Anglais\n\nCertifications\n• Ethical Hacker — Cisco Networking Academy\n• Relational Database Certification — freeCodeCamp	completed
2	2026-12-04 08:24:08.538274	CV_Elmahdi_Bahadia-2.pdf	Elmahdi Bahadia\nData Scientist & Machine Learning Engineer\nÉtudiant en Master en Analyse des Données & IA, je recherche un stage PFE en Data Science, ML ou Data Engineering. J'opère sur\nla conception de pipelines scalables (Medallion, PySpark, kaa), l'architecture d'IA avancée (LLMs, RAG, multi-agents) et le\ndéploiement applicatif (FastAPI, Docker). Prêt à transformer vos déﬁs Data complexes en solutions hautes perfomance.\nMaster d’Excellence, Faculté des Sciences d'Agadir — Agadir, Maroc Depuis 2025\nen Analytique des Données et Intelligence Artiﬁcielle\nLicence d’Excellence, Faculté des Sciences d'Agadir — Agadir, Maroc De sept. 2024 à juin 2025\nen Analytique des Données et Intelligence Artiﬁcielle\nDiplôme Universitaire de Technologie, École Supérieure de Technologie — Essaouira, Maroc De sept. 2022 à mars 2024\nen Informatique Décisionnelle et Science de Données\nStagiaire Développeur IA & Vision par Ordinateur, WibiTech — Agadir, Maroc D'avr. 2024 à juin 2024\nArchitecture Full-Stack & Temps Réel : Développement d'une plateforme (React, FastAPI) pour le traitement ﬂuide de ﬂux visuels.\nDeep Learning Edge (TensorFlow.js) : Exécution côté client de modules de vision par ordinateur (âge, genre, expressions).\nIngénierie API REST : Conception d'APIs robustes pour la gestion de galerie d'images et la télémetrie des données.\nStagiaire Développeur d'Applications Mobiles, Ayour Concept — Agadir, Maroc De juin 2023 à août 2023\nMobile Cross-Platform : Développement d'une application e-commerce iOS/Android sous Flutter & Dart.\nIntégration API RESTful : Connexion des services dédié à la taxation et la gestion dynamique des produits en temps réel.\nSécurité & Backend (Firebase) : Intégration de Firebase pour l'authentiﬁcation sécurisée et la gestion des données.\nNexus AI — Plateforme d'IA Générative Multi-Agents pour l'Éducation\nConception d'une plateforme d'IA Générative à agents autonomes (LangChain, LangGraph) sur architecture Django/FastAPI. Le\nsystème automatise la correction académique (évaluation par barème, détection d'erreurs, appréciations) et fournit aux étudiants un\nmodule interactif de génération de résolutions guidées.\nAegisOps — Plateforme AIOps de Surveillance et d'Auto-Correction\nDéveloppement d'une plateforme de microservices dédiée à la télémétrie en temps réel et à la détection d'anomalies par Deep\nLearning, communiquant via gRPC. Le système intègre une brique d'auto-correction pilotée par des agents autonomes capables de\ngénérer, valider et appliquer en toute sécurité des correctifs d'infrastructure au sein d'environnements isolés.\nCoreQuery — Moteur de Recherche Intelligent & Multi-Agents (Deep Search)\nDéveloppement d'un moteur de recherche avancé propulsé par des agents autonomes et des techniques sophistiquées de prompt\nengineering, spécialisé dans la recherche approfondie et l'exploration exhaustive de thématiques complexes sous tous leurs angles. La\nplateforme orchestre des requêtes multi-sources et synthétise l'information pour générer automatiquement des rapports d'analyse\nstructurés, détaillés et exploitables.\nComptoir-DWH — Entrepôt de Données & Architecture Medallion\nConception et mise en œuvre d'un pipeline de données de bout en bout structurant un entrepôt de données selon l'architecture\nMedallion, alimenté par des scripts SQL sous Microsoft SQL Server. Le projet intègre également des tableaux de bord analytiques\nainsi que des traitements de Data Mining et de Machine Learning exécutés à l'aide de PySpark sur la plateforme Databricks.\nLangages de Programmation : Python, C/C++, JavaScript, Go, PHP, SQL.\nIntelligence Artiﬁcielle & Data Science : IA Générative, Machine Learning, Deep Learning, Vision par Ordinateur, NLP, LLMs,\nFine-Tuning, RAG, Systems Multi-Agents, Prompt Engineering, LangChain, LangGraph, PyTorch, TensorFlow, Scikit-Learn, Hugging\nFace, MLOps.\nData Engineering & Big Data : Apache Spark, PySpark, Apache Airﬂow, Apache NiFi, Kaa, Databricks, Delta Lake, Apache\nIceberg, Apache Hudi, Talend, ETL / ELT, modélisation des données (Data Warehouse, Data Lake, Lakehouse, Architecture\nMedallion).\nDéveloppement Full-Stack & Mobile : FastAPI, Django, React, Flutter, REST APIs, gRPC.\nBases de données & Search : PostgreSQL, MySQL, SQL Server, Oracle Database, MongoDB, Elasticsearch.\nVisualisation de données & BI : Power BI, Tableau, Matplotlib, Seaborn, Apache Superset.\nDevOps, Cloud & Outils : Docker, Kubernetes, Podman, Linux Administration, Microsoft Azure, Git, GitHub.\nLangues : Arabe, Français, Anglais.\nEthical Hacker — Cisco Networking Academy\nRelational Database Certiﬁcation — freeCodeCamp\nelmahdibahadia@gmail.com • Casablanca, Maroc • linkedin : www.linkedin.com/in/elmahdi-bahadia • 0707-885628\nDiplômes et Formations\nExpériences professionnelles\nProjets représentatifs\nCompétences\nFormations complémentaires	We are looking for a detail-oriented Data Analyst to turn complex raw datasets into clear, actionable business insights. You will partner closely with product, engineering, and operations teams to track key performance indicators (KPIs), build automated dashboards, and uncover trends that drive strategic decisions.	{"name": "Elmahdi Bahadia", "email": "elmahdibahadia@gmail.com", "phone": "0707-885628", "skills": [], "summary": "", "location": "", "education": [], "certifications": [], "work_experience": []}	{"keywords": ["Data Analyst", "raw datasets", "KPIs", "dashboards", "trends", "product", "engineering", "operations"], "seniority": "Not specified", "key_requirements": ["detail-oriented", "Data Analyst", "turn complex raw datasets into actionable insights", "partner with product, engineering, operations", "track KPIs", "build automated dashboards", "uncover trends"], "must_have_skills": ["data analysis", "KPI tracking", "dashboard building", "trend analysis", "cross-functional collaboration"], "responsibilities": ["turn raw datasets into actionable insights", "partner with product, engineering, operations teams", "track key performance indicators", "build automated dashboards", "uncover trends that drive decisions"]}	{"name": "Elmahdi Bahadia", "email": "elmahdibahadia@gmail.com", "phone": "0707-885628", "location": "", "summary": "", "work_experience": [], "education": [], "skills": [], "certifications": []}	Elmahdi Bahadia\nEmail: elmahdibahadia@gmail.com\nPhone: 0707-885628\n\nProfessional Summary\n\nWork Experience\n\nEducation\n\nSkills\n\nCertifications	completed
\.


--
-- Name: cv_sessions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: cvuser
--

SELECT pg_catalog.setval('public.cv_sessions_id_seq', 2, true);


--
-- Name: cv_sessions cv_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: cvuser
--

ALTER TABLE ONLY public.cv_sessions
    ADD CONSTRAINT cv_sessions_pkey PRIMARY KEY (id);


--
-- Name: idx_cv_sessions_created_at; Type: INDEX; Schema: public; Owner: cvuser
--

CREATE INDEX idx_cv_sessions_created_at ON public.cv_sessions USING btree (created_at DESC);


--
-- PostgreSQL database dump complete
--

\unrestrict 14770J50NSagOx2kIjV1Bt1sAxfwabnRz9NppM2igAFgZWTUb6NBqeXrg76ELHS

