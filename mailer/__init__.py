"""E-mail sender (phase 12): sends the orders in ops.email_outbox.

The API and the scheduled jobs only write orders (transactional outbox, decision 97); this
separate process (container "mailer", same image as the API) renders them with Jinja2 in
German or English and sends them by SMTP. See docs/runbook.md, "Mailer".
"""
