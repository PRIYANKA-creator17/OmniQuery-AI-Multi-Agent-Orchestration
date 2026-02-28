"""Generate synthetic enterprise documents for vector retrieval."""

from __future__ import annotations

import json
import random
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parents[1] / "raw" / "synthetic_docs"
EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"


# ---------- Document Templates ----------

HR_POLICIES = [
    {
        "title": "Remote Work Policy",
        "body": (
            "Employees may work remotely up to 3 days per week with manager approval. "
            "Remote workers must maintain core hours from 10 AM to 4 PM local time. "
            "All remote work arrangements must be documented in the HR portal. "
            "Equipment allowance of $500 is provided annually for home office setup. "
            "VPN connection is mandatory for accessing internal systems remotely. "
            "Employees must ensure a reliable internet connection with minimum 25 Mbps speed. "
            "Remote work privileges may be revoked if performance metrics decline below expectations."
        ),
        "category": "hr_policy",
        "tags": ["remote", "work-from-home", "flexible"],
    },
    {
        "title": "Annual Leave Policy",
        "body": (
            "Full-time employees receive 20 days of paid annual leave per calendar year. "
            "Leave accrues at 1.67 days per month of service. "
            "Unused leave up to 5 days may be carried forward to the next year. "
            "Leave requests must be submitted at least 2 weeks in advance for periods exceeding 3 days. "
            "During peak business periods (Q4), leave approval is subject to team capacity. "
            "Part-time employees receive pro-rated leave based on contracted hours. "
            "Maternity and paternity leave are governed by a separate policy document."
        ),
        "category": "hr_policy",
        "tags": ["leave", "vacation", "time-off"],
    },
    {
        "title": "Employee Code of Conduct",
        "body": (
            "All employees must act with integrity, honesty, and respect toward colleagues and clients. "
            "Discrimination, harassment, or bullying of any kind is strictly prohibited. "
            "Confidential company information must not be shared externally without authorization. "
            "Employees must declare any conflicts of interest to their direct manager. "
            "Use of company resources for personal purposes should be minimal and reasonable. "
            "Violations of this code may result in disciplinary action up to and including termination. "
            "Employees are encouraged to report concerns through the anonymous ethics hotline."
        ),
        "category": "hr_policy",
        "tags": ["conduct", "ethics", "compliance"],
    },
    {
        "title": "Performance Review Process",
        "body": (
            "Performance reviews are conducted bi-annually in June and December. "
            "Employees must complete a self-assessment form two weeks before the review meeting. "
            "Managers evaluate performance against pre-set OKRs and competency frameworks. "
            "Ratings use a 5-point scale: Exceptional, Exceeds Expectations, Meets Expectations, "
            "Needs Improvement, and Unsatisfactory. "
            "Performance improvement plans are initiated for employees rated Needs Improvement "
            "for two consecutive review cycles. "
            "Compensation adjustments are tied to the December review cycle."
        ),
        "category": "hr_policy",
        "tags": ["review", "performance", "okr"],
    },
    {
        "title": "Expense Reimbursement Policy",
        "body": (
            "Business expenses must be submitted within 30 days of the transaction date. "
            "All expenses over $50 require a receipt or invoice. "
            "Travel expenses are capped at $200 per day for domestic travel and $350 for international. "
            "Hotel bookings should be within the company's preferred vendor list. "
            "Client entertainment expenses require prior manager approval for amounts exceeding $100. "
            "Expense reports are processed bi-weekly with reimbursement via direct deposit. "
            "Fraudulent expense claims will result in immediate disciplinary action."
        ),
        "category": "hr_policy",
        "tags": ["expense", "reimbursement", "travel"],
    },
]

IT_DOCS = [
    {
        "title": "VPN Setup Guide",
        "body": (
            "To connect to the corporate VPN, install the FortiClient application from the IT portal. "
            "Configure the VPN with server address vpn.company.internal and port 443. "
            "Use your Active Directory credentials (same as email login) for authentication. "
            "Two-factor authentication via the Authenticator app is required for all VPN connections. "
            "If you experience connection issues, verify your internet connection first. "
            "Contact the IT helpdesk at support@company.internal if issues persist after restarting the client. "
            "VPN sessions automatically disconnect after 12 hours of inactivity."
        ),
        "category": "it_knowledge",
        "tags": ["vpn", "network", "security"],
    },
    {
        "title": "Password Reset Procedure",
        "body": (
            "Passwords expire every 90 days and must be changed before expiration. "
            "To reset your password, visit the self-service portal at identity.company.internal. "
            "New passwords must be at least 12 characters with uppercase, lowercase, numbers, and symbols. "
            "Previous 10 passwords cannot be reused. "
            "If locked out, contact the IT helpdesk with your employee ID for manual reset. "
            "Temporary passwords expire after 24 hours and must be changed upon first login. "
            "Password managers are recommended; the company provides a licensed KeePass deployment."
        ),
        "category": "it_knowledge",
        "tags": ["password", "security", "access"],
    },
    {
        "title": "Software Installation Request Process",
        "body": (
            "All software installations must be requested through the IT Service Portal. "
            "Approved software from the company catalog can be self-installed via Software Center. "
            "Non-catalog software requires IT security review which takes 5-10 business days. "
            "Open-source software must be reviewed for license compatibility before approval. "
            "Administrator privileges are not granted to standard user accounts. "
            "Emergency software needs can be escalated through the IT manager on-call. "
            "Unauthorized software installations may trigger security alerts and policy violations."
        ),
        "category": "it_knowledge",
        "tags": ["software", "installation", "request"],
    },
    {
        "title": "Data Backup and Recovery",
        "body": (
            "All work files must be stored on OneDrive or the company SharePoint site. "
            "Local hard drive data is not backed up by IT and will be lost if the device fails. "
            "OneDrive files are backed up every 6 hours with 30-day version history. "
            "Database backups run nightly with weekly full backups and daily incremental backups. "
            "To request file recovery, submit a ticket specifying the file path and approximate date. "
            "Recovery requests are fulfilled within 2 business days for standard priority. "
            "Critical data recovery can be expedited with manager approval."
        ),
        "category": "it_knowledge",
        "tags": ["backup", "recovery", "data"],
    },
    {
        "title": "Multi-Factor Authentication (MFA) Setup",
        "body": (
            "MFA is mandatory for all employees accessing company systems. "
            "Download the Microsoft Authenticator app on your personal mobile device. "
            "Register your device at mfa.company.internal using your corporate email. "
            "Scan the QR code displayed on screen with the Authenticator app. "
            "Backup codes are generated during setup — store them in a secure location. "
            "If you lose access to your MFA device, contact IT helpdesk for a temporary bypass code. "
            "Hardware security keys (YubiKey) are available for employees who prefer physical tokens."
        ),
        "category": "it_knowledge",
        "tags": ["mfa", "authentication", "security"],
    },
]

PRODUCT_DOCS = [
    {
        "title": "OmniPlatform API Overview",
        "body": (
            "The OmniPlatform REST API provides programmatic access to all platform features. "
            "Authentication uses OAuth 2.0 with JWT bearer tokens. "
            "Rate limits are set to 1000 requests per minute per API key. "
            "All endpoints accept and return JSON with UTF-8 encoding. "
            "API versioning follows semantic versioning with the prefix /api/v{major}. "
            "Webhook callbacks are supported for asynchronous operations. "
            "SDKs are available for Python, JavaScript, and Go."
        ),
        "category": "product_docs",
        "tags": ["api", "rest", "development"],
    },
    {
        "title": "Data Pipeline Architecture",
        "body": (
            "The data pipeline processes events in near real-time using Apache Kafka. "
            "Events are produced by microservices and consumed by the analytics engine. "
            "Schema validation uses Avro schemas registered in the Schema Registry. "
            "Dead letter queues capture failed events for manual review and reprocessing. "
            "Data is stored in a lakehouse architecture with Delta Lake format on S3. "
            "ETL jobs run on Apache Spark with daily batch processing at 2 AM UTC. "
            "Data retention policy is 7 years for financial data, 2 years for operational logs."
        ),
        "category": "product_docs",
        "tags": ["pipeline", "kafka", "architecture"],
    },
    {
        "title": "Incident Response Playbook",
        "body": (
            "Security incidents are classified into four severity levels: Critical, High, Medium, Low. "
            "Critical incidents (data breach, system compromise) require immediate escalation to CISO. "
            "The incident commander role rotates weekly among senior engineers. "
            "Communication during incidents uses the dedicated #incident Slack channel. "
            "Post-incident reviews must be completed within 48 hours of resolution. "
            "Root cause analysis documents are stored in the incident management system. "
            "Quarterly tabletop exercises simulate incidents to test team readiness."
        ),
        "category": "product_docs",
        "tags": ["incident", "security", "response"],
    },
    {
        "title": "Customer Onboarding Workflow",
        "body": (
            "New customers are assigned a dedicated customer success manager within 24 hours. "
            "The onboarding process follows a 30-60-90 day milestone framework. "
            "Day 1-30: Account setup, initial training sessions, and data migration. "
            "Day 31-60: Feature adoption tracking and first business review meeting. "
            "Day 61-90: Advanced training, integration setup, and success metric benchmarking. "
            "Automated email sequences guide customers through each onboarding phase. "
            "NPS surveys are sent at day 30 and day 90 to measure onboarding satisfaction."
        ),
        "category": "product_docs",
        "tags": ["onboarding", "customer", "workflow"],
    },
    {
        "title": "Service Level Agreement (SLA) Framework",
        "body": (
            "Platform uptime SLA guarantees 99.9% availability measured monthly. "
            "Planned maintenance windows are scheduled for Sundays 2-6 AM UTC with 72-hour notice. "
            "Support response times: Critical — 1 hour, High — 4 hours, Medium — 8 hours, Low — 24 hours. "
            "SLA credits are issued as service credits applied to the next billing cycle. "
            "Downtime exceeding 0.1% in a month results in 10% credit; exceeding 1% results in 30% credit. "
            "SLA exclusions include force majeure events and customer-caused outages. "
            "Monthly SLA reports are published on the status page by the 5th of each month."
        ),
        "category": "product_docs",
        "tags": ["sla", "uptime", "support"],
    },
]

COMPLIANCE_DOCS = [
    {
        "title": "GDPR Data Processing Guidelines",
        "body": (
            "All personal data processing must have a documented legal basis under GDPR Article 6. "
            "Data subjects have the right to access, rectification, erasure, and portability of their data. "
            "Data processing activities must be recorded in the company's Record of Processing Activities. "
            "Privacy impact assessments are mandatory for new projects processing personal data. "
            "Data breaches must be reported to the supervisory authority within 72 hours. "
            "Third-party data processors must sign Data Processing Agreements before receiving data. "
            "Cross-border data transfers require Standard Contractual Clauses or adequacy decisions."
        ),
        "category": "compliance",
        "tags": ["gdpr", "privacy", "data-protection"],
    },
    {
        "title": "Information Security Classification",
        "body": (
            "Data is classified into four levels: Public, Internal, Confidential, and Restricted. "
            "Public data can be freely shared without restrictions. "
            "Internal data is for employee use only and must not be shared externally. "
            "Confidential data requires encryption at rest and in transit. "
            "Restricted data (PII, financial records) requires access logging and approval workflows. "
            "All employees must complete annual information security classification training. "
            "Mislabeling data classification is a reportable security event."
        ),
        "category": "compliance",
        "tags": ["security", "classification", "data"],
    },
    {
        "title": "Third-Party Vendor Risk Assessment",
        "body": (
            "All vendors processing company data must complete a security questionnaire. "
            "Vendors are rated as Low, Medium, or High risk based on data sensitivity and access scope. "
            "High-risk vendors require annual on-site or virtual security audits. "
            "SOC 2 Type II certification is mandatory for vendors handling customer data. "
            "Vendor contracts must include security requirements, breach notification clauses, and termination rights. "
            "The vendor risk register is reviewed quarterly by the Information Security team. "
            "Vendors failing to meet security requirements have 90 days to remediate or face contract termination."
        ),
        "category": "compliance",
        "tags": ["vendor", "risk", "assessment"],
    },
]


def _generate_additional_docs(count: int) -> list[dict]:
    """Generate additional docs by varying templates."""
    random.seed(42)
    departments = ["Engineering", "Marketing", "Sales", "Finance", "Operations", "Legal", "HR"]
    topics = [
        "travel booking", "meeting room reservation", "equipment procurement",
        "training program enrollment", "intern onboarding", "exit interview process",
        "budget approval workflow", "project status reporting", "team retrospective format",
        "knowledge sharing sessions", "cross-team collaboration guidelines",
        "emergency contact procedures", "office safety protocols",
        "sustainability initiatives", "diversity and inclusion programs",
    ]
    docs = []
    for i in range(count):
        dept = random.choice(departments)
        topic = random.choice(topics)
        docs.append({
            "title": f"{dept} Department: {topic.title()} Guidelines",
            "body": (
                f"This document outlines the {topic} procedures for the {dept} department. "
                f"All {dept} team members are expected to follow these guidelines. "
                f"The process was last updated in Q{random.randint(1,4)} 2024. "
                f"For questions, contact the {dept} department head or the HR business partner. "
                f"Exceptions to this policy require written approval from the VP of {dept}. "
                f"Annual review of this policy is conducted by the {dept} leadership team. "
                f"Non-compliance will be addressed through the standard disciplinary process."
            ),
            "category": "operational",
            "tags": [dept.lower(), topic.split()[0], "guidelines"],
        })
    return docs


def _generate_eval_questions(docs: list[dict]) -> list[dict]:
    """Generate retrieval evaluation pairs."""
    questions = [
        {"query": "What is the remote work policy?", "relevant_doc_ids": [0], "route": "vector"},
        {"query": "How many days of annual leave do employees get?", "relevant_doc_ids": [1], "route": "vector"},
        {"query": "How do I reset my password?", "relevant_doc_ids": [6], "route": "vector"},
        {"query": "What is the VPN server address?", "relevant_doc_ids": [5], "route": "vector"},
        {"query": "How do I set up multi-factor authentication?", "relevant_doc_ids": [9], "route": "vector"},
        {"query": "What are the SLA uptime guarantees?", "relevant_doc_ids": [14], "route": "vector"},
        {"query": "How should I handle a data breach under GDPR?", "relevant_doc_ids": [15], "route": "vector"},
        {"query": "What is the expense reimbursement limit for travel?", "relevant_doc_ids": [4], "route": "vector"},
        {"query": "How do I request new software installation?", "relevant_doc_ids": [7], "route": "vector"},
        {"query": "What are the data classification levels?", "relevant_doc_ids": [16], "route": "vector"},
        {"query": "Explain the performance review process", "relevant_doc_ids": [3], "route": "vector"},
        {"query": "What is the incident severity classification?", "relevant_doc_ids": [12], "route": "vector"},
        {"query": "How does customer onboarding work?", "relevant_doc_ids": [13], "route": "vector"},
        {"query": "What are the code of conduct rules?", "relevant_doc_ids": [2], "route": "vector"},
        {"query": "How are vendor risks assessed?", "relevant_doc_ids": [17], "route": "vector"},
    ]
    return questions


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    all_docs = HR_POLICIES + IT_DOCS + PRODUCT_DOCS + COMPLIANCE_DOCS
    additional = _generate_additional_docs(500 - len(all_docs))
    all_docs.extend(additional)

    # Write corpus
    corpus_path = RAW_DIR / "corpus.jsonl"
    with open(corpus_path, "w") as f:
        for i, doc in enumerate(all_docs):
            record = {"id": i, "title": doc["title"], "text": doc["body"],
                       "category": doc["category"], "tags": doc["tags"]}
            f.write(json.dumps(record) + "\n")
    print(f"Generated {len(all_docs)} enterprise documents -> {corpus_path}")

    # Write eval set
    eval_questions = _generate_eval_questions(all_docs)
    eval_path = EVAL_DIR / "retrieval_gold.jsonl"
    with open(eval_path, "w") as f:
        for q in eval_questions:
            f.write(json.dumps(q) + "\n")
    print(f"Generated {len(eval_questions)} retrieval eval questions -> {eval_path}")

    # Write routing eval set (combined SQL + vector)
    routing_path = EVAL_DIR / "routing_gold.jsonl"
    routing_examples = []
    # Vector examples from doc questions
    for q in eval_questions:
        routing_examples.append({"query": q["query"], "expected_route": "vector"})
    # SQL examples
    sql_queries = [
        "What are the top 5 products by revenue?",
        "How many orders were placed in 2024?",
        "What is the average product rating?",
        "Which customers placed more than 10 orders?",
        "Total revenue per month this year?",
        "How many products in each category?",
        "What is the average order value?",
        "Top 3 cities by customer count?",
        "Show products with zero reviews",
        "What percentage of orders are cancelled?",
        "List the 10 most expensive products",
        "How many items were sold per product?",
        "What is total revenue from Electronics?",
        "Count orders by status",
        "Average shipping time by month?",
    ]
    for q in sql_queries:
        routing_examples.append({"query": q, "expected_route": "sql"})
    # Hybrid examples
    hybrid_queries = [
        "What is the return policy for orders above $500?",
        "How does our SLA compare to the average response time in Q4?",
        "What training is recommended for employees in departments with low review scores?",
        "Which vendor policies apply to our top-spending product categories?",
        "What compliance requirements exist for our highest-revenue customer segments?",
    ]
    for q in hybrid_queries:
        routing_examples.append({"query": q, "expected_route": "hybrid"})

    with open(routing_path, "w") as f:
        for ex in routing_examples:
            f.write(json.dumps(ex) + "\n")
    print(f"Generated {len(routing_examples)} routing eval examples -> {routing_path}")


if __name__ == "__main__":
    main()
