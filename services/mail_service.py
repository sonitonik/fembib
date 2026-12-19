import smtplib
from email.mime.text import MIMEText
from datetime import date, timedelta
from database.db import SessionLocal
from models.loan import Loan
from collections import defaultdict
from dotenv import load_dotenv
import os
from sqlalchemy.orm import joinedload


load_dotenv()

try:
    import streamlit as st
    SMTP_SERVER = st.secrets.get("SMTP_SERVER", os.getenv("SMTP_SERVER", ""))
    SMTP_PORT = int(st.secrets.get("SMTP_PORT", os.getenv("SMTP_PORT", "465")))
    SMTP_USER = st.secrets.get("SMTP_USER", os.getenv("SMTP_USER", ""))
    SMTP_PASSWORD = st.secrets.get("SMTP_PASSWORD", os.getenv("SMTP_PASSWORD", ""))
except Exception:
    SMTP_SERVER = os.getenv("SMTP_SERVER", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")


def send_mail(to_adress: str, subject: str, body: str):
    msg = MIMEText(body, 'plain', 'utf-8')
    msg['Subject'] = subject
    msg['From'] = SMTP_USER
    msg['To'] = to_adress

    with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT) as server:
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, to_adress, msg.as_string())


def _group_by_user(loans):
    grouped = defaultdict(list)
    for loan in loans:
        grouped[loan.user].append(loan)
    return grouped


def _book_list(user_loans):
    return '\n'.join(
        f"- {loan.book.title} (fällig am {loan.due_date.strftime('%d.%m.%Y')})"
        for loan in user_loans
    )


def mail_reminder():
    session = SessionLocal()
    today = date.today()

    day_predue = today + timedelta(days=7)       # 7 Tage vor Fälligkeit
    day_last = today + timedelta(days=1)         # 1 Tag vor Fälligkeit
    day_overdue = today - timedelta(days=2)      # 2 Tage nach Fälligkeit

    # Schutz gegen doppelten Versand am selben Tag
    not_sent_today = (
        (Loan.last_reminder_sent == None) |
        (Loan.last_reminder_sent < today)
    )

    try:
        # --- 1) Eine Woche vor Fälligkeit ---
        loans = (session.query(Loan)
                 .filter(Loan.status.in_(['active']))
                 .filter(Loan.due_date == day_predue)
                 .filter(not_sent_today)
                 .options(joinedload(Loan.book), joinedload(Loan.user))
                 .all())

        for user, user_loans in _group_by_user(loans).items():
            body = (
                f'Liebe Nutzer:in {user.name},\n\n'
                f'wir möchten Dich daran erinnern, dass folgende Bücher '
                f'in einer Woche zurückgegeben werden müssen:\n\n'
                f'{_book_list(user_loans)}\n\n'
                f'Bitte gib diese rechtzeitig zurück.\n\n'
                f'Deine FemBib'
            )
            send_mail(to_adress=user.mail,
                      subject='Erinnerung: Bücher bald fällig',
                      body=body)
            for loan in user_loans:
                loan.last_reminder_sent = today
            session.commit()

        # --- 2) Einen Tag vor Fälligkeit ---
        loans = (session.query(Loan)
                 .filter(Loan.status.in_(['active']))
                 .filter(Loan.due_date == day_last)
                 .filter(not_sent_today)
                 .options(joinedload(Loan.book), joinedload(Loan.user))
                 .all())

        for user, user_loans in _group_by_user(loans).items():
            body = (
                f'Liebe Nutzer:in {user.name},\n\n'
                f'wir möchten Dich daran erinnern, dass folgende Bücher '
                f'morgen zurückgegeben werden müssen:\n\n'
                f'{_book_list(user_loans)}\n\n'
                f'Bitte gib diese rechtzeitig zurück.\n\n'
                f'Deine FemBib'
            )
            send_mail(to_adress=user.mail,
                      subject='Erinnerung: Bücher morgen fällig',
                      body=body)
            for loan in user_loans:
                loan.last_reminder_sent = today
            session.commit()

        # --- 3) Zwei Tage nach Fälligkeit ---
        loans = (session.query(Loan)
                 .filter(Loan.status.in_(['active', 'overdue']))
                 .filter(Loan.due_date == day_overdue)
                 .filter(not_sent_today)
                 .options(joinedload(Loan.book), joinedload(Loan.user))
                 .all())

        for user, user_loans in _group_by_user(loans).items():
            body = (
                f'Huhu, {user.name},\n\n'
                f'hast du uns etwa vergessen??\n\n'
                f'Wir warten auf unser Buch / unsere Bücher:\n\n'
                f'{_book_list(user_loans)}\n\n'
                f'Wir sehen, du hast einen richtig guten Geschmack, aber bitte '
                f'gib das Buch / die Bücher so schnell wie möglich zurück, '
                f'denn auch andere möchten es lesen :)\n\n'
                f'Deine FemBib'
            )
            send_mail(to_adress=user.mail,
                      subject='Rückgabe überfällig',
                      body=body)
            for loan in user_loans:
                loan.last_reminder_sent = today
            session.commit()

    finally:
        session.close()


if __name__ == "__main__":
    mail_reminder()