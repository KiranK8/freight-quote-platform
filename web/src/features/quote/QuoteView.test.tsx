import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { quote } from '../../test/fixtures';
import { renderPage } from '../../test/render';
import { QuoteView } from './QuoteView';

describe('quote page', () => {
  it('shows the amounts as returned and buttons from allowed_actions', async () => {
    await renderPage(<QuoteView quote={quote()} />);
    const gross = await screen.findByTestId('gross');
    expect(gross.textContent?.replace(/\s/g, ' ')).toBe('592,76 €');
    expect(screen.getByRole('button', { name: 'Annehmen' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Ablehnen' })).toBeInTheDocument();
    expect(screen.getByTestId('chargeable')).toHaveTextContent(
      'Frachtpflichtiges Gewicht 2.400 kg',
    );
  });

  it.each([
    [['ACCEPT'], ['Annehmen'], ['Ablehnen']],
    [['DECLINE'], ['Ablehnen'], ['Annehmen']],
    [[], [], ['Annehmen', 'Ablehnen', 'PDF herunterladen']],
    [['DOWNLOAD_PDF', 'DOWNLOAD_XLSX'], ['PDF herunterladen', 'Excel herunterladen'], ['Annehmen']],
  ])('allowed_actions %j -> buttons %j', async (allowed, shown, hidden) => {
    await renderPage(
      <QuoteView quote={quote({ allowed_actions: allowed as ('ACCEPT' | 'DECLINE')[] })} />,
    );
    for (const name of shown) expect(screen.getByRole('button', { name })).toBeInTheDocument();
    for (const name of hidden)
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument();
  });

  it('accepted quote: no buttons even if the status alone would not tell', async () => {
    await renderPage(<QuoteView quote={quote({ status: 'ACCEPTED', allowed_actions: [] })} />);
    for (const badge of screen.getAllByTestId('status'))
      expect(badge).toHaveTextContent('Angenommen');
    expect(screen.queryByRole('button', { name: 'Annehmen' })).not.toBeInTheDocument();
  });

  it('pending quote: no lines, no amounts, the checking text', async () => {
    await renderPage(
      <QuoteView
        quote={quote({
          status: 'PENDING_APPROVAL',
          lines: [],
          net_eur: null,
          vat_eur: null,
          gross_eur: null,
          allowed_actions: [],
          messages: [
            {
              code: 'PRICE_IN_REVIEW',
              message_de: 'Ihr Preis wird geprüft.',
              message_en: 'Being checked.',
            },
          ],
        })}
      />,
    );
    expect(screen.queryByTestId('gross')).not.toBeInTheDocument();
    expect(screen.queryByText(/€/)).not.toBeInTheDocument();
    expect(screen.getByTestId('pending')).toBeInTheDocument();
    expect(screen.getByText('Diese Seite aktualisiert sich automatisch.')).toBeInTheDocument();
  });

  it('shows the analyst message of a rejected quote', async () => {
    await renderPage(
      <QuoteView
        quote={quote({
          status: 'WITHDRAWN',
          allowed_actions: [],
          messages: [
            {
              code: 'MESSAGE_FROM_PRICING',
              message_de: 'Leider nicht möglich.',
              message_en: 'Not possible.',
            },
          ],
        })}
      />,
    );
    expect(screen.getByTestId('message-MESSAGE_FROM_PRICING')).toHaveTextContent(
      'Leider nicht möglich.',
    );
  });
});
