-- Quote statuses (the API's state machine, docs/api.md) with their reporting group:
-- OPEN (still running), WON, LOST. status_key -1 = unknown.

select * from (values
    (1, 'DRAFT',            'Entwurf',            'Draft',           'OPEN', false),
    (2, 'SHOWN',            'Angezeigt',          'Shown',           'OPEN', false),
    (3, 'PENDING_APPROVAL', 'In Prüfung',         'Being checked',   'OPEN', false),
    (4, 'APPROVED',         'Freigegeben',        'Approved',        'OPEN', false),
    (5, 'ACCEPTED',         'Angenommen',         'Accepted',        'WON',  true),
    (6, 'DECLINED',         'Abgelehnt',          'Declined',        'LOST', true),
    (7, 'EXPIRED',          'Abgelaufen',         'Expired',         'LOST', true),
    (8, 'WITHDRAWN',        'Zurückgezogen',      'Withdrawn',       'LOST', true),
    (-1, null,              'unbekannt',          'unknown',         'OPEN', false)
) as s (status_key, status, status_de, status_en, outcome_group, is_decided)
