// Short names for the generated API types (src/api/schema.ts, `npm run gen:api`).
import type { components } from './schema';

type S = components['schemas'];

export type QuoteRequestBody = S['QuoteRequestBody'];
export type QuoteResponse = S['QuoteResponse'];
export type Option = S['Option'];
export type QuoteDetail = S['QuoteDetail'];
export type QuoteList = S['QuoteList'];
export type QuoteSummary = S['QuoteSummary'];
export type OptionRef = S['OptionRef'];
export type Line = S['Line'];
export type Text = S['Text'];
export type ErrorItem = S['ErrorItem'];
export type ErrorResponse = S['ErrorResponse'];
export type ActionResult = S['ActionResult'];
export type AcceptBody = S['AcceptBody'];
export type DeclineBody = S['DeclineBody'];
export type RejectBody = S['RejectBody'];
export type FormOptions = S['FormOptions'];
export type PackagingOption = S['PackagingOption'];
export type PostcodeInfo = S['PostcodeInfo'];
export type PickupDates = S['PickupDates'];
export type CompanyProfile = S['CompanyProfile'];
export type QuoteTerms = S['QuoteTerms'];
export type Me = S['Me'];
export type GuestRequest = S['GuestRequest'];
export type AdminUser = S['AdminUser'];
export type AdminUserList = S['AdminUserList'];
export type QuoteAction = Option['allowed_actions'][number];
export type AnalystQueue = S['AnalystQueue'];
export type AnalystQueueItem = S['AnalystQueueItem'];
export type AnalystQuoteDetail = S['AnalystQuoteDetail'];
export type AnalystQuoteView = S['AnalystQuoteView'];
export type AnalystOption = S['AnalystOption'];
export type AnalystHistory = S['AnalystHistory'];
export type QuoteStatus = QuoteDetail['status'];
export type DeclineReason = DeclineBody['reason'];
