// Website settings: what this website shows. They change the website only - the API and
// the pricing engine keep supporting everything (decision 133).

export const siteConfig = {
  /** Footer links to Legal notice, Privacy and Terms. The pages and their routes stay.
   *  Must be true before go-live: Impressum and Datenschutz are a legal requirement
   *  (docs/open_questions.md). */
  show_legal_links: false,
  /** Service levels customers can choose on this website, in this order. FIXED_TIME is
   *  priced by the API but not offered here. */
  offered_service_levels: ['STANDARD', 'EXPRESS', 'FIXED_DAY'] as readonly string[],
};

/** Only the service levels this website offers (form options, drafts, stored requests). */
export function offeredLevels<T>(items: readonly T[], code: (item: T) => string): T[] {
  return items.filter((item) => siteConfig.offered_service_levels.includes(code(item)));
}
