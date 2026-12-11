"""Generate the sample policy PDFs. Run: python sample_docs/build_samples.py

All content is fictional (Acme Ltd) and exists only to demo and evaluate retrieval.
"""
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

DOCS = {
    "leave_policy": ("Acme Ltd Leave Policy", [
        ["Annual leave is 24 days per year. Up to 5 unused days can be carried into the next year.",
         "Leave longer than 5 consecutive days needs manager approval at least 14 days in advance.",
         "Public holidays are 10 days per year and are not deducted from annual leave."],
        ["Sick leave is 10 days per year. A medical note is required after 3 consecutive days.",
         "Parental leave is 16 weeks fully paid and can be taken within the first year after the birth or adoption.",
         "Bereavement leave is 5 days for immediate family. Unpaid leave of up to 3 months needs HR approval."]]),
    "it_security_policy": ("Acme Ltd IT Security Policy", [
        ["Passwords must be changed every 90 days and be at least 12 characters long.",
         "Lost or stolen laptops must be reported to the security team within 2 hours.",
         "Phishing emails should be forwarded to security@acme.example and then deleted.",
         "Multi-factor authentication is mandatory for all remote access."],
        ["New software may only be installed after approval from the IT department.",
         "USB storage devices must be encrypted before they hold company data.",
         "Company data is classified as public, internal, confidential or restricted.",
         "Backups run nightly and are kept for 35 days. A severity 1 incident must be acknowledged within 15 minutes."]]),
    "expense_policy": ("Acme Ltd Expense Policy", [
        ["Meals while travelling are reimbursed up to 40 dollars per day with receipts.",
         "Flights over 6 hours may be booked in premium economy with director approval.",
         "Expense reports must be submitted within 30 days of the purchase."],
        ["Hotels are reimbursed up to 180 dollars per night. Receipts are required for any expense over 25 dollars.",
         "Client entertainment is limited to 75 dollars per person and needs a manager's approval beforehand.",
         "The corporate card must never be used for personal purchases. Mileage is reimbursed at 0.60 dollars per mile."]]),
    "remote_work_policy": ("Acme Ltd Remote Work Policy", [
        ["Employees work in the office 3 days per week under the hybrid model. Core hours are 10:00 to 15:00 local time.",
         "A one-time home office stipend of 500 dollars is available after the first month of employment.",
         "An internet allowance of 40 dollars per month is paid to remote employees."],
        ["Working from another country is allowed for up to 20 days per year with manager approval.",
         "Company equipment must be returned within 14 days after the last working day.",
         "Remote employees must be reachable on chat during core hours."]]),
    "onboarding_guide": ("Acme Ltd Onboarding Guide", [
        ["New laptops are provisioned within 2 working days of the start date. Every new hire gets an assigned buddy for the first 6 weeks.",
         "Mandatory security and compliance training must be completed within the first 2 weeks.",
         "Benefits enrollment must be finished within 30 days of joining."],
        ["The probation period is 3 months. Reviews take place at 30, 60 and 90 days.",
         "The first-day schedule starts with a welcome meeting at 9:30 and an IT setup session at 11:00."]]),
    "benefits_guide": ("Acme Ltd Benefits Guide", [
        ["The company pays 80 percent of the health insurance premium for employees. Dependents are covered at 50 percent.",
         "The retirement plan matches employee contributions up to 4 percent of salary.",
         "Each employee has a learning budget of 1,200 dollars per year for courses and conferences."],
        ["A wellness allowance of 25 dollars per month can be used for a gym membership.",
         "Employee referral bonus is 2,000 dollars, paid after the referred hire completes 6 months.",
         "Stock options vest over 4 years with a 1 year cliff."]]),
}

def build(out: Path) -> None:
    styles = getSampleStyleSheet()
    for name, (title, pages) in DOCS.items():
        story = []
        for i, lines in enumerate(pages):
            if i:
                story.append(PageBreak())
            story.append(Paragraph(f"{title} (sample document).", styles["Heading2"]))
            story.append(Spacer(1, 10))
            for line in lines:
                story.append(Paragraph(line, styles["BodyText"]))
                story.append(Spacer(1, 8))
        SimpleDocTemplate(str(out / f"{name}.pdf"), pagesize=letter, title=title).build(story)

if __name__ == "__main__":
    build(Path(__file__).parent)
