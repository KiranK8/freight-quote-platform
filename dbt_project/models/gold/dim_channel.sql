-- Who asked: a logged-in customer or a guest. channel_key -1 = unknown.

select * from (values
    (1,  'CUSTOMER', 'Kunde (angemeldet)', 'Customer (logged in)'),
    (2,  'GUEST',    'Gast',               'Guest'),
    (-1, null,       'unbekannt',          'unknown')
) as c (channel_key, channel, channel_de, channel_en)
