// Types of the quote API, generated from its OpenAPI description by `npm run gen:api`.
// Do not edit by hand; run the script again after an API change.

export interface paths {
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** The API process is alive */
        get: operations["health_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Database and reference data reachable */
        get: operations["ready_ready_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/postcodes/{plz}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Town and state of a German postcode */
        get: operations["get_postcode_api_v1_postcodes__plz__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reference/form-options": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Choices and date limits for the request form */
        get: operations["get_form_options_api_v1_reference_form_options_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reference/company": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Public company profile (name, address, register) for header and legal pages */
        get: operations["get_company_api_v1_reference_company_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reference/terms": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Quote terms in German or English */
        get: operations["get_terms_api_v1_reference_terms_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/preview/measures": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** 1.6: volume, loading metres, chargeable weight and route of the goods (no price) */
        post: operations["post_preview_measures_api_v1_preview_measures_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reference/pickup-dates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Days a pickup may be requested on (holidays of the pickup's state) */
        get: operations["get_pickup_dates_api_v1_reference_pickup_dates_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/locations/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** 1.7: postcodes and places in Germany for the 'Postcode or city' field */
        get: operations["get_location_search_api_v1_locations_search_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/locations/postcodes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** 1.7: all postcodes of one place ('show all N postcodes') */
        get: operations["get_location_postcodes_api_v1_locations_postcodes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** The logged-in user */
        get: operations["get_me_api_v1_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/quotes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** My quotes */
        get: operations["list_quotes_api_v1_quotes_get"];
        put?: never;
        /** Submit a freight request and get the priced options */
        post: operations["create_quote_api_v1_quotes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/quotes/{quote_no}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** One quote */
        get: operations["get_quote_api_v1_quotes__quote_no__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/quotes/{quote_no}/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Accept an option of the request (the other options are withdrawn) */
        post: operations["accept_quote_api_v1_quotes__quote_no__accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/quotes/{quote_no}/decline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Decline a quote with a reason */
        post: operations["decline_quote_api_v1_quotes__quote_no__decline_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/quotes/{quote_no}/request": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** The request behind a quote, to pre-fill 'change request' (new request_id needed) */
        get: operations["get_quote_request_api_v1_quotes__quote_no__request_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/quotes/{quote_no}/{kind}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** The quote as PDF or Excel (once the price has been shown) */
        get: operations["download_quote_api_v1_quotes__quote_no___kind__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guest/requests/{token}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** The guest's request with all options (the private link, 1.5) */
        get: operations["get_guest_request_api_v1_guest_requests__token__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guest/requests/{token}/quotes/{quote_no}/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Accept an option of the guest's request */
        post: operations["accept_guest_request_api_v1_guest_requests__token__quotes__quote_no__accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guest/requests/{token}/quotes/{quote_no}/decline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Decline an option of the guest's request */
        post: operations["decline_guest_request_api_v1_guest_requests__token__quotes__quote_no__decline_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guest/requests/{token}/quotes/{quote_no}/{kind}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** An option of the guest's request as PDF or Excel */
        get: operations["download_guest_request_api_v1_guest_requests__token__quotes__quote_no___kind__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guest/quotes/{token}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Guest quote */
        get: operations["get_guest_quote_api_v1_guest_quotes__token__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guest/quotes/{token}/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Accept */
        post: operations["accept_guest_quote_api_v1_guest_quotes__token__accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guest/quotes/{token}/decline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Decline */
        post: operations["decline_guest_quote_api_v1_guest_quotes__token__decline_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guest/quotes/{token}/{kind}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** The guest's quote as PDF or Excel */
        get: operations["download_guest_quote_api_v1_guest_quotes__token___kind__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analyst/summary": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** 1.6: key figures of the approval queue */
        get: operations["get_summary_api_v1_analyst_summary_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analyst/queue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Quotes to approve */
        get: operations["get_queue_api_v1_analyst_queue_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analyst/quotes/{quote_no}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Quote */
        get: operations["get_analyst_quote_api_v1_analyst_quotes__quote_no__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analyst/requests/{request_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** A request as priced at submission (also requests without a price) */
        get: operations["get_analyst_request_api_v1_analyst_requests__request_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analyst/quotes/{quote_no}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Approve */
        post: operations["approve_quote_api_v1_analyst_quotes__quote_no__approve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analyst/quotes/{quote_no}/reject": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reject */
        post: operations["reject_quote_api_v1_analyst_quotes__quote_no__reject_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/analyst/quotes/{quote_no}/reprice": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Price the request again with today's reference data */
        post: operations["reprice_quote_api_v1_analyst_quotes__quote_no__reprice_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** State of the API */
        get: operations["status_api_v1_admin_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/cache/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Reload reference data */
        post: operations["refresh_cache_api_v1_admin_cache_refresh_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Login accounts */
        get: operations["list_users_api_v1_admin_users_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/users/{user_id}/link": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Link the account to a customer and activate it */
        post: operations["link_user_api_v1_admin_users__user_id__link_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/users/{user_id}/role": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Set the role (the same realm role must be granted in Keycloak) */
        post: operations["set_role_api_v1_admin_users__user_id__role_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/users/{user_id}/block": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Block */
        post: operations["block_user_api_v1_admin_users__user_id__block_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AcceptBody */
        AcceptBody: {
            /**
             * Option
             * @description Service level of the option to accept; the other options of the request are withdrawn
             * @enum {string}
             */
            option: "STANDARD" | "EXPRESS" | "FIXED_DAY" | "FIXED_TIME";
        };
        /** ActionResult */
        ActionResult: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Quote Number */
            quote_number: string;
            /** Version */
            version: number;
            /**
             * Status
             * @enum {string}
             */
            status: "DRAFT" | "SHOWN" | "PENDING_APPROVAL" | "APPROVED" | "ACCEPTED" | "DECLINED" | "EXPIRED" | "WITHDRAWN";
            /**
             * Valid Until
             * Format: date
             */
            valid_until: string;
            /**
             * Withdrawn
             * @description Quotes withdrawn by this action
             */
            withdrawn: components["schemas"]["OptionRef"][];
            /**
             * New Versions
             * @description Reprice: the new versions
             */
            new_versions: components["schemas"]["OptionRef"][];
        };
        /** AdminStatus */
        AdminStatus: {
            /** Version */
            version: string;
            /** App Env */
            app_env: string;
            /** Today */
            today: string;
            /** Reference Build Db */
            reference_build_db: string | null;
            /** Cache */
            cache: {
                [key: string]: unknown;
            };
            /** Pool */
            pool: {
                [key: string]: unknown;
            };
            /** Quotes By Status */
            quotes_by_status: {
                [key: string]: number;
            };
            /** Outbox By Status */
            outbox_by_status: {
                [key: string]: number;
            };
            /** Rate Limits */
            rate_limits: {
                [key: string]: unknown;
            };
        };
        /** AdminUser */
        AdminUser: {
            /** User Id */
            user_id: string;
            /** Email */
            email: string;
            /** Name */
            name: string | null;
            /**
             * Role
             * @enum {string}
             */
            role: "CUSTOMER" | "ANALYST" | "ADMIN";
            /**
             * Status
             * @enum {string}
             */
            status: "ACTIVE" | "PENDING" | "BLOCKED";
            /** Customer Id */
            customer_id: string | null;
            /** Customer Name */
            customer_name: string | null;
            /**
             * Suggested Customer Id
             * @description Customer of the e-mail domain (app.customer_domain), to be confirmed
             */
            suggested_customer_id: string | null;
            /** Suggested Customer Name */
            suggested_customer_name: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Last Login At */
            last_login_at: string | null;
        };
        /** AdminUserList */
        AdminUserList: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Items */
            items: components["schemas"]["AdminUser"][];
            /** Total */
            total: number;
        };
        /** AnalystHistory */
        AnalystHistory: {
            /** Verdict */
            verdict: string;
            /** Scope */
            scope: string | null;
            /** Compared */
            compared: string | null;
            /** Band Code */
            band_code: string | null;
            /** Value */
            value: string | null;
            /** N */
            n: number;
            /** P10 */
            p10: string | null;
            /** Median */
            median: string | null;
            /** P90 */
            p90: string | null;
        };
        /** AnalystOption */
        AnalystOption: {
            /** Quote Number */
            quote_number: string | null;
            /** Version */
            version: number | null;
            /** Service Level */
            service_level: string;
            /**
             * Status
             * @enum {string}
             */
            status: "DRAFT" | "SHOWN" | "PENDING_APPROVAL" | "APPROVED" | "ACCEPTED" | "DECLINED" | "EXPIRED" | "WITHDRAWN";
            /** Valid Until */
            valid_until: string | null;
            /**
             * Lines
             * @description Empty while being checked
             */
            lines: components["schemas"]["Line"][];
            /** Net Eur */
            net_eur: string | null;
            /** Vat Eur */
            vat_eur: string | null;
            /** Gross Eur */
            gross_eur: string | null;
            /** Guest Link */
            guest_link: string | null;
            /**
             * Allowed Actions
             * @description 1.1: what the customer can do with the quote now
             */
            allowed_actions: ("ACCEPT" | "DECLINE" | "DOWNLOAD_PDF" | "DOWNLOAD_XLSX")[];
            /** Service Type */
            service_type: string;
            /** Vehicle */
            vehicle: string | null;
            /** Price Source */
            price_source: string;
            /** Contract Id */
            contract_id: string | null;
            /** Tariff Id */
            tariff_id: string | null;
            /** Zone */
            zone: number;
            /** Road Km */
            road_km: number;
            /** Cost Eur */
            cost_eur: string | null;
            /** Margin Pct */
            margin_pct: string | null;
            history: components["schemas"]["AnalystHistory"];
            /** Decision Reasons */
            decision_reasons: components["schemas"]["Text"][];
        };
        /** AnalystQueue */
        AnalystQueue: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /**
             * Review Target Hours
             * @description 1.2: approval target in working hours (highlight above)
             */
            review_target_hours: string | null;
            /** Items */
            items: components["schemas"]["AnalystQueueItem"][];
            /** Total */
            total: number;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
        };
        /** AnalystQueueItem */
        AnalystQueueItem: {
            /** Quote Number */
            quote_number: string;
            /** Version */
            version: number;
            /**
             * Created At
             * @description 1.2: when it was created
             */
            created_at: string | null;
            /**
             * Waiting Working Hours
             * @description 1.2: working hours waited so far (office hours, holidays)
             */
            waiting_working_hours: string | null;
            /** Customer Id */
            customer_id: string | null;
            /** Service Level */
            service_level: string;
            /** Service Type */
            service_type: string;
            /**
             * Price Date
             * Format: date
             */
            price_date: string;
            /**
             * Issue Date
             * Format: date
             */
            issue_date: string;
            /**
             * Valid Until
             * Format: date
             */
            valid_until: string;
            /** Gross Eur */
            gross_eur: string;
            /** Margin Pct */
            margin_pct: string | null;
            /** Decision Reasons */
            decision_reasons: string[];
        };
        /**
         * AnalystQuoteDetail
         * @description The quote with the figures behind the decision, its events and all versions.
         */
        AnalystQuoteDetail: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Quote Number */
            quote_number: string;
            /** Version */
            version: number;
            /**
             * Status
             * @enum {string}
             */
            status: "DRAFT" | "SHOWN" | "PENDING_APPROVAL" | "APPROVED" | "ACCEPTED" | "DECLINED" | "EXPIRED" | "WITHDRAWN";
            /** Service Level */
            service_level: string;
            /** Request Id */
            request_id: string;
            /** Customer Reference */
            customer_reference: string | null;
            /**
             * Price Date
             * Format: date
             */
            price_date: string;
            /**
             * Issue Date
             * Format: date
             */
            issue_date: string;
            /**
             * Valid Until
             * Format: date
             */
            valid_until: string;
            /** Pickup Plz */
            pickup_plz: string;
            /** Pickup City */
            pickup_city: string | null;
            /**
             * Pickup Date
             * Format: date
             */
            pickup_date: string;
            /** Delivery Plz */
            delivery_plz: string;
            /** Delivery City */
            delivery_city: string | null;
            /** Chargeable Weight Kg */
            chargeable_weight_kg: string;
            /**
             * Lines
             * @description Empty until the price is shown
             */
            lines: components["schemas"]["Line"][];
            /** Net Eur */
            net_eur: string | null;
            /** Vat Eur */
            vat_eur: string | null;
            /** Gross Eur */
            gross_eur: string | null;
            /** Allowed Actions */
            allowed_actions: ("ACCEPT" | "DECLINE" | "DOWNLOAD_PDF" | "DOWNLOAD_XLSX")[];
            /**
             * Other Options
             * @description The other options (service levels) of the request
             */
            other_options: components["schemas"]["OptionRef"][];
            /** Messages */
            messages: components["schemas"]["Text"][];
            /**
             * Goods
             * @description 1.2: the goods lines
             */
            goods: components["schemas"]["GoodsSummary"][];
            /** @description 1.2: how the chargeable weight was found */
            chargeable_weight: components["schemas"]["ChargeableWeight"] | null;
            /**
             * Defaults Applied
             * @description 1.2: sizes taken from the packaging type
             */
            defaults_applied: components["schemas"]["DefaultApplied"][];
            /**
             * Warnings
             * @description 1.2: notes for the customer, e.g. diesel provisional
             */
            warnings: components["schemas"]["Text"][];
            /**
             * Guest Request Link
             * @description 1.5: opened with an old per-option guest link - the request's link
             */
            guest_request_link: string | null;
            /** Customer Id */
            customer_id: string | null;
            /** Service Type */
            service_type: string;
            /** Contract Id */
            contract_id: string | null;
            /** Tariff Id */
            tariff_id: string | null;
            /** Zone */
            zone: string | null;
            /** Distance Km */
            distance_km: string;
            /** Price Source */
            price_source: string;
            /** Cost Eur */
            cost_eur: string | null;
            /** Margin Pct */
            margin_pct: string | null;
            /**
             * Min Margin Pct
             * @description 1.6: minimum margin of ref.margin_policy on the price date
             */
            min_margin_pct: string | null;
            history: components["schemas"]["AnalystHistory"];
            /** Decision Reasons */
            decision_reasons: components["schemas"]["Text"][];
            /** Approved By */
            approved_by: string | null;
            /** Approved At */
            approved_at: string | null;
            /** Events */
            events: components["schemas"]["QuoteEventOut"][];
            /** Versions */
            versions: components["schemas"]["OptionRef"][];
        };
        /**
         * AnalystQuoteView
         * @description Everything of the customer answer plus the figures behind the decision.
         */
        AnalystQuoteView: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Request Id */
            request_id: string;
            /**
             * Request Status
             * @enum {string}
             */
            request_status: "PRICED" | "NEEDS_APPROVAL";
            /** Customer Id */
            customer_id: string | null;
            /**
             * Price Date
             * Format: date
             */
            price_date: string;
            /** Options */
            options: components["schemas"]["AnalystOption"][];
            /** Unpriced Reasons */
            unpriced_reasons: components["schemas"]["Text"][];
            /** Defaults Applied */
            defaults_applied: components["schemas"]["DefaultApplied"][];
            /** Warnings */
            warnings: components["schemas"]["Text"][];
            /** Trace Summary */
            trace_summary: string[];
        };
        /** AnalystSummary */
        AnalystSummary: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /**
             * Waiting
             * @description Quotes waiting for approval
             */
            waiting: number;
            /** Oldest Waiting Working Hours */
            oldest_waiting_working_hours: string | null;
            /** Review Target Hours */
            review_target_hours: string | null;
            /** Approved Today */
            approved_today: number;
            /** Average Margin Pct Waiting */
            average_margin_pct_waiting: string | null;
        };
        /** ApproveBody */
        ApproveBody: {
            /**
             * Note
             * @description Internal note
             */
            note?: string | null;
        };
        /** CacheRefresh */
        CacheRefresh: {
            /** Cleared Entries */
            cleared_entries: number;
            /** Reference Build */
            reference_build: string | null;
        };
        /**
         * ChargeableWeight
         * @description 1.2: the three weights the engine compared and the highest one, with a text.
         */
        ChargeableWeight: {
            /** Actual Kg */
            actual_kg: string;
            /** Volume M3 */
            volume_m3: string;
            /** Volume Weight Kg */
            volume_weight_kg: string;
            /** Ldm */
            ldm: string;
            /** Ldm Weight Kg */
            ldm_weight_kg: string;
            /** Chargeable Kg */
            chargeable_kg: string;
            /**
             * Basis
             * @enum {string}
             */
            basis: "ACTUAL" | "VOLUME" | "LDM";
            explanation: components["schemas"]["Text"];
        };
        /** CodeName */
        CodeName: {
            /** Code */
            code: string;
            /** Name De */
            name_de: string;
            /** Name En */
            name_en: string;
        };
        /**
         * CompanyProfile
         * @description The public company data (letterhead, Impressum); never bank details.
         */
        CompanyProfile: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Name */
            name: string;
            /** Street */
            street: string | null;
            /** Plz */
            plz: string | null;
            /** City */
            city: string | null;
            /** Country */
            country: string | null;
            /** Phone */
            phone: string | null;
            /** Email */
            email: string | null;
            /** Website */
            website: string | null;
            /** Vat Id */
            vat_id: string | null;
            /** Register Court */
            register_court: string | null;
            /** Register No */
            register_no: string | null;
            /** Managing Director */
            managing_director: string | null;
        };
        /** DeclineBody */
        DeclineBody: {
            /**
             * Reason
             * @enum {string}
             */
            reason: "PRICE" | "TRANSIT_TIME" | "SERVICE" | "OTHER";
            /** Text */
            text?: string | null;
        };
        /** DefaultApplied */
        DefaultApplied: {
            /** Field */
            field: string;
            /** Value */
            value: string;
            /** Source */
            source: string;
        };
        /** ErrorItem */
        ErrorItem: {
            /** Field */
            field: string | null;
            /** Code */
            code: string;
            /** Message De */
            message_de: string;
            /** Message En */
            message_en: string;
        };
        /** ErrorResponse */
        ErrorResponse: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Request Id */
            request_id: string | null;
            /** Errors */
            errors: components["schemas"]["ErrorItem"][];
            /**
             * Error Id
             * @description Unexpected errors (500): id to find the details in the log
             */
            error_id: string | null;
        };
        /** FormOptions */
        FormOptions: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /**
             * Today
             * Format: date
             */
            today: string;
            /**
             * Earliest Pickup Date
             * Format: date
             */
            earliest_pickup_date: string;
            /**
             * Latest Pickup Date
             * Format: date
             */
            latest_pickup_date: string;
            /** Service Levels */
            service_levels: components["schemas"]["ServiceLevelOption"][];
            /** Packaging */
            packaging: components["schemas"]["PackagingOption"][];
            /** Extras */
            extras: components["schemas"]["CodeName"][];
            /** Decline Reasons */
            decline_reasons: components["schemas"]["CodeName"][];
            /**
             * Service Types
             * @description 1.6: how the shipment type is chosen (ref.service_type_rule valid today)
             */
            service_types: components["schemas"]["ServiceTypeLimit"][];
            /**
             * Quote Validity Days
             * @description 1.6: days a quote stays valid (rule setting validity_days)
             */
            quote_validity_days: number | null;
            /**
             * Review Target Hours
             * @description 1.6: working hours in which a checked quote is answered
             */
            review_target_hours: string | null;
        };
        /** GoodsLine */
        GoodsLine: {
            /** Quantity */
            quantity: number;
            /**
             * Packaging
             * @description Packaging code of ref.packaging_type, e.g. EUP
             */
            packaging: string;
            /** Description */
            description?: string | null;
            /**
             * Length Cm
             * @description Empty: packaging default
             */
            length_cm?: number | string | null;
            /** Width Cm */
            width_cm?: number | string | null;
            /**
             * Height Cm
             * @description Empty: packaging maximum height
             */
            height_cm?: number | string | null;
            /** Weight Per Unit Kg */
            weight_per_unit_kg?: number | string | null;
            /** Total Weight Kg */
            total_weight_kg?: number | string | null;
            /**
             * Stackable
             * @description Empty: packaging default
             */
            stackable?: boolean | null;
        };
        /**
         * GoodsSummary
         * @description 1.2: one goods line as stored (sizes after packaging defaults).
         */
        GoodsSummary: {
            /** Quantity */
            quantity: number;
            /** Packaging */
            packaging: string;
            /** Description */
            description: string | null;
            /** Length Cm */
            length_cm: string | null;
            /** Width Cm */
            width_cm: string | null;
            /** Height Cm */
            height_cm: string | null;
            /** Total Weight Kg */
            total_weight_kg: string;
            /** Stackable */
            stackable: boolean;
        };
        /**
         * GuestRequest
         * @description A guest's request with all its options (the page behind the private link, 1.5).
         */
        GuestRequest: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Guest Link */
            guest_link: string;
            /** Options */
            options: components["schemas"]["QuoteDetail"][];
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** Health */
        Health: {
            /** Status */
            status: string;
        };
        /** Line */
        Line: {
            /** Charge Code */
            charge_code: string;
            /**
             * Description
             * @description Text of the line in the language of the Accept-Language header (de or en, default de; contract 1.3)
             */
            description: string;
            /** Basis */
            basis: string;
            /** Rate */
            rate: string;
            /** Quantity */
            quantity: string;
            /** Unit */
            unit: string;
            /** Amount */
            amount: string;
            /** Vat Rate */
            vat_rate: string;
        };
        /** LinkCustomerBody */
        LinkCustomerBody: {
            /** Customer Id */
            customer_id: string;
        };
        /**
         * LocationOption
         * @description 1.7: one suggestion of the "Postcode or city" field (located GeoNames places only).
         */
        LocationOption: {
            /** Plz */
            plz: string;
            /**
             * City
             * @description Main place of the postcode
             */
            city: string;
            /**
             * Place
             * @description The matched place when it is not the main place (a district)
             */
            place: string | null;
            /** State */
            state: string | null;
            /**
             * Label
             * @description "80335 M�nchen": postcode and the place that fills the form
             */
            label: string;
            /**
             * Matched By
             * @enum {string}
             */
            matched_by: "PLZ" | "PLZ_PREFIX" | "NAME" | "EXONYM" | "SIMILAR";
            /**
             * Exonym
             * @description The English name typed ("Munich")
             */
            exonym: string | null;
            /**
             * Postcode Count
             * @description Postcodes of this place in this state (show all when > 1)
             * @default 1
             */
            postcode_count: number;
        };
        /**
         * LocationSearch
         * @description 1.7: answer of GET /locations/search and GET /locations/postcodes.
         */
        LocationSearch: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Query */
            query: string;
            /** Results */
            results: components["schemas"]["LocationOption"][];
            /**
             * Total
             * @description All matches; results holds at most `limit` of them
             */
            total: number;
            /**
             * Outside Germany
             * @description The text is a known place outside Germany (no suggestion)
             * @default false
             */
            outside_germany: boolean;
        };
        /**
         * Me
         * @description Who is logged in (shown in the header and step 1 of the form).
         */
        Me: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** User Id */
            user_id: string;
            /** Name */
            name: string | null;
            /**
             * Role
             * @enum {string}
             */
            role: "CUSTOMER" | "ANALYST" | "ADMIN";
            /** Customer Id */
            customer_id: string | null;
            /** Customer Name */
            customer_name: string | null;
            /**
             * Email
             * @description Login e-mail (contract 1.4)
             */
            email: string | null;
            /**
             * Status
             * @description PENDING: an administrator still has to link the customer
             * @default ACTIVE
             * @enum {string}
             */
            status: "ACTIVE" | "PENDING" | "BLOCKED";
        };
        /** Option */
        Option: {
            /** Quote Number */
            quote_number: string | null;
            /** Version */
            version: number | null;
            /** Service Level */
            service_level: string;
            /**
             * Status
             * @enum {string}
             */
            status: "DRAFT" | "SHOWN" | "PENDING_APPROVAL" | "APPROVED" | "ACCEPTED" | "DECLINED" | "EXPIRED" | "WITHDRAWN";
            /** Valid Until */
            valid_until: string | null;
            /**
             * Lines
             * @description Empty while being checked
             */
            lines: components["schemas"]["Line"][];
            /** Net Eur */
            net_eur: string | null;
            /** Vat Eur */
            vat_eur: string | null;
            /** Gross Eur */
            gross_eur: string | null;
            /** Guest Link */
            guest_link: string | null;
            /**
             * Allowed Actions
             * @description 1.1: what the customer can do with the quote now
             */
            allowed_actions: ("ACCEPT" | "DECLINE" | "DOWNLOAD_PDF" | "DOWNLOAD_XLSX")[];
        };
        /** OptionRef */
        OptionRef: {
            /** Quote Number */
            quote_number: string;
            /** Version */
            version: number;
            /** Service Level */
            service_level: string;
            /**
             * Status
             * @enum {string}
             */
            status: "DRAFT" | "SHOWN" | "PENDING_APPROVAL" | "APPROVED" | "ACCEPTED" | "DECLINED" | "EXPIRED" | "WITHDRAWN";
        };
        /** PackagingOption */
        PackagingOption: {
            /** Code */
            code: string;
            /** Name De */
            name_de: string;
            /** Name En */
            name_en: string;
            /** Length Cm */
            length_cm: string | null;
            /** Width Cm */
            width_cm: string | null;
            /** Max Height Cm */
            max_height_cm: string | null;
            /** Default Stackable */
            default_stackable: boolean;
            /**
             * Dimensions Required
             * @description True: no fixed size, all three sizes needed
             */
            dimensions_required: boolean;
        };
        /**
         * PickupDates
         * @description Days a pickup may be requested on; the server still checks every request.
         */
        PickupDates: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /**
             * Today
             * Format: date
             */
            today: string;
            /**
             * Plz
             * @description Pickup postcode the days are for
             */
            plz: string | null;
            /**
             * State
             * @description Federal state whose holidays apply
             */
            state: string | null;
            /**
             * Earliest
             * Format: date
             */
            earliest: string;
            /**
             * Latest
             * Format: date
             */
            latest: string;
            /**
             * Dates
             * @description Every allowed day between earliest and latest
             */
            dates: string[];
        };
        /** PostcodeInfo */
        PostcodeInfo: {
            /** Plz */
            plz: string;
            /** City */
            city: string;
            /** State */
            state: string | null;
            /**
             * Location Accuracy
             * @description EXACT, PLZ3_CENTROID or PLZ2_CENTROID
             */
            location_accuracy: string;
            /**
             * Places
             * @description 1.2: all located places of the postcode, to choose from
             */
            places: string[];
        };
        /** PreviewLine */
        PreviewLine: {
            /** Quantity */
            quantity: number;
            /** Packaging */
            packaging: string;
            /** Length Cm */
            length_cm: string;
            /** Width Cm */
            width_cm: string;
            /** Stackable */
            stackable: boolean;
            /**
             * Ldm
             * @description Loading metres of this line (stackable factor applied)
             */
            ldm: string;
        };
        /** PreviewMeasures */
        PreviewMeasures: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Lines */
            lines: components["schemas"]["PreviewLine"][];
            /** @description Empty when no goods lines were sent (route only) */
            chargeable_weight: components["schemas"]["ChargeableWeight"] | null;
            /**
             * Service Type
             * @description Empty: no goods lines, or more than one full truck
             */
            service_type: ("GROUPAGE" | "PART_LOAD" | "FTL") | null;
            /**
             * Truck Ldm
             * @description Loading metres of a full truck (rule TRUCK_LDM)
             */
            truck_ldm: string;
            /** @description Only when both postcodes are known */
            route: components["schemas"]["PreviewRoute"] | null;
        };
        /**
         * PreviewMeasuresBody
         * @description 1.6: the goods (and optionally the route) of a request being filled in; no prices.
         */
        PreviewMeasuresBody: {
            /** Lines */
            lines: components["schemas"]["GoodsLine"][];
            /** Pickup Plz */
            pickup_plz?: string | null;
            /** Delivery Plz */
            delivery_plz?: string | null;
            /**
             * Dedicated Truck
             * @default false
             */
            dedicated_truck?: boolean;
        };
        /** PreviewRoute */
        PreviewRoute: {
            pickup: components["schemas"]["RoutePoint"];
            delivery: components["schemas"]["RoutePoint"];
            /**
             * Road Km
             * @description Road km as the pricing engine uses it
             */
            road_km: number;
        };
        /**
         * QuoteDetail
         * @description One stored quote (latest version) as its customer or guest sees it: amounts only once
         *     the price was shown (SHOWN or APPROVED, also after accept, decline or expiry); never
         *     cost, margin, history or reason codes.
         */
        QuoteDetail: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Quote Number */
            quote_number: string;
            /** Version */
            version: number;
            /**
             * Status
             * @enum {string}
             */
            status: "DRAFT" | "SHOWN" | "PENDING_APPROVAL" | "APPROVED" | "ACCEPTED" | "DECLINED" | "EXPIRED" | "WITHDRAWN";
            /** Service Level */
            service_level: string;
            /** Request Id */
            request_id: string;
            /** Customer Reference */
            customer_reference: string | null;
            /**
             * Price Date
             * Format: date
             */
            price_date: string;
            /**
             * Issue Date
             * Format: date
             */
            issue_date: string;
            /**
             * Valid Until
             * Format: date
             */
            valid_until: string;
            /** Pickup Plz */
            pickup_plz: string;
            /** Pickup City */
            pickup_city: string | null;
            /**
             * Pickup Date
             * Format: date
             */
            pickup_date: string;
            /** Delivery Plz */
            delivery_plz: string;
            /** Delivery City */
            delivery_city: string | null;
            /** Chargeable Weight Kg */
            chargeable_weight_kg: string;
            /**
             * Lines
             * @description Empty until the price is shown
             */
            lines: components["schemas"]["Line"][];
            /** Net Eur */
            net_eur: string | null;
            /** Vat Eur */
            vat_eur: string | null;
            /** Gross Eur */
            gross_eur: string | null;
            /** Allowed Actions */
            allowed_actions: ("ACCEPT" | "DECLINE" | "DOWNLOAD_PDF" | "DOWNLOAD_XLSX")[];
            /**
             * Other Options
             * @description The other options (service levels) of the request
             */
            other_options: components["schemas"]["OptionRef"][];
            /** Messages */
            messages: components["schemas"]["Text"][];
            /**
             * Goods
             * @description 1.2: the goods lines
             */
            goods: components["schemas"]["GoodsSummary"][];
            /** @description 1.2: how the chargeable weight was found */
            chargeable_weight: components["schemas"]["ChargeableWeight"] | null;
            /**
             * Defaults Applied
             * @description 1.2: sizes taken from the packaging type
             */
            defaults_applied: components["schemas"]["DefaultApplied"][];
            /**
             * Warnings
             * @description 1.2: notes for the customer, e.g. diesel provisional
             */
            warnings: components["schemas"]["Text"][];
            /**
             * Guest Request Link
             * @description 1.5: opened with an old per-option guest link - the request's link
             */
            guest_request_link: string | null;
        };
        /** QuoteEventOut */
        QuoteEventOut: {
            /** Event */
            event: string;
            /**
             * At
             * Format: date-time
             */
            at: string;
            /** User Id */
            user_id: string | null;
            /** Detail */
            detail: {
                [key: string]: unknown;
            };
        };
        /** QuoteList */
        QuoteList: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Items */
            items: components["schemas"]["QuoteSummary"][];
            /** Total */
            total: number;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
        };
        /**
         * QuoteResponse
         * @description Answer to customers and guests.
         */
        QuoteResponse: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /** Request Id */
            request_id: string;
            /**
             * Request Status
             * @enum {string}
             */
            request_status: "PRICED" | "NEEDS_APPROVAL";
            /**
             * Price Date
             * Format: date
             */
            price_date: string;
            /** Options */
            options: components["schemas"]["Option"][];
            /**
             * Guest Link
             * @description Guests: the one private link to all options of the request (1.5)
             */
            guest_link: string | null;
            /** Defaults Applied */
            defaults_applied: components["schemas"]["DefaultApplied"][];
            /** Warnings */
            warnings: components["schemas"]["Text"][];
            /** Messages */
            messages: components["schemas"]["Text"][];
        };
        /** QuoteSummary */
        QuoteSummary: {
            /** Quote Number */
            quote_number: string;
            /** Version */
            version: number;
            /**
             * Status
             * @enum {string}
             */
            status: "DRAFT" | "SHOWN" | "PENDING_APPROVAL" | "APPROVED" | "ACCEPTED" | "DECLINED" | "EXPIRED" | "WITHDRAWN";
            /** Service Level */
            service_level: string;
            /** Customer Reference */
            customer_reference: string | null;
            /**
             * Price Date
             * Format: date
             */
            price_date: string;
            /**
             * Valid Until
             * Format: date
             */
            valid_until: string;
            /** Pickup Plz */
            pickup_plz: string;
            /** Delivery Plz */
            delivery_plz: string;
            /**
             * Gross Eur
             * @description Empty until the price is shown
             */
            gross_eur: string | null;
        };
        /** QuoteTerms */
        QuoteTerms: {
            /**
             * Schema Version
             * @default 1.7
             * @constant
             */
            schema_version: "1.7";
            /**
             * Language
             * @enum {string}
             */
            language: "de" | "en";
            /** Terms */
            terms: components["schemas"]["TermItem"][];
        };
        /** Ready */
        Ready: {
            /** Status */
            status: string;
            /** Database */
            database: string;
            /** Reference Build */
            reference_build: string | null;
            /** Price Lists */
            price_lists: number;
        };
        /** RejectBody */
        RejectBody: {
            /**
             * Reason
             * @description Internal reason
             */
            reason: string;
            /**
             * Customer Message
             * @description Shown to the customer and sent by e-mail
             */
            customer_message: string;
        };
        /** RoutePoint */
        RoutePoint: {
            /** Plz */
            plz: string;
            /** City */
            city: string;
            /** Lat */
            lat: string;
            /** Lon */
            lon: string;
            /** Location Accuracy */
            location_accuracy: string;
        };
        /** ServiceLevelOption */
        ServiceLevelOption: {
            /** Code */
            code: string;
            /** Name De */
            name_de: string;
            /** Name En */
            name_en: string;
            /**
             * Transit Days
             * @description 1.6: planned transit time in working days (ref.service_level)
             */
            transit_days: number | null;
        };
        /**
         * ServiceTypeLimit
         * @description 1.6: the first service type (by priority) whose limits the shipment fits is used.
         */
        ServiceTypeLimit: {
            /**
             * Service Type
             * @enum {string}
             */
            service_type: "GROUPAGE" | "PART_LOAD" | "FTL";
            /** Max Chargeable Kg */
            max_chargeable_kg: string;
            /** Max Ldm */
            max_ldm: string;
            /** Priority */
            priority: number;
        };
        /** SetRoleBody */
        SetRoleBody: {
            /**
             * Role
             * @enum {string}
             */
            role: "CUSTOMER" | "ANALYST" | "ADMIN";
        };
        /** TermItem */
        TermItem: {
            /** No */
            no: number;
            /** Text */
            text: string;
        };
        /** Text */
        Text: {
            /** Code */
            code: string;
            /** Message De */
            message_de: string;
            /** Message En */
            message_en: string;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /** Adr */
        Adr: {
            /**
             * Un Numbers
             * @description 4-digit UN numbers
             */
            un_numbers?: string[];
        };
        /** Delivery */
        Delivery: {
            /**
             * Company
             * @default null
             */
            company?: string | null;
            /**
             * Street
             * @default null
             */
            street?: string | null;
            /** Plz */
            plz: string;
            /**
             * City
             * @default null
             */
            city?: string | null;
            /**
             * Country
             * @default DE
             */
            country?: string;
            /**
             * Date
             * @description Wanted delivery day (or use deadline)
             * @default null
             */
            date?: string | null;
            /**
             * Deadline
             * @description Deliver at the latest on this day
             * @default null
             */
            deadline?: string | null;
        };
        /** Extras */
        Extras: {
            /**
             * Tail Lift Pickup
             * @default false
             */
            tail_lift_pickup?: boolean;
            /**
             * Tail Lift Delivery
             * @default false
             */
            tail_lift_delivery?: boolean;
            /**
             * Avis
             * @default false
             */
            avis?: boolean;
            /**
             * Pallet Exchange
             * @default false
             */
            pallet_exchange?: boolean;
        };
        /**
         * Guest
         * @description Contact of a visitor without customer account (only for guests).
         */
        Guest: {
            /**
             * Company
             * @default null
             */
            company?: string | null;
            /**
             * Name
             * @default null
             */
            name?: string | null;
            /**
             * Email
             * @default null
             */
            email?: string | null;
            /**
             * Phone
             * @default null
             */
            phone?: string | null;
        };
        /** Pickup */
        Pickup: {
            /**
             * Company
             * @default null
             */
            company?: string | null;
            /**
             * Street
             * @default null
             */
            street?: string | null;
            /**
             * Plz
             * @description German postcode, 5 digits
             */
            plz: string;
            /**
             * City
             * @default null
             */
            city?: string | null;
            /**
             * Country
             * @default DE
             */
            country?: string;
            /**
             * Date
             * Format: date
             */
            date: string;
            /**
             * Time Window
             * @default null
             */
            time_window?: string | null;
        };
        /**
         * QuoteRequestBody
         * @description What the browser sends for a freight request.
         */
        QuoteRequestBody: {
            /**
             * Schema Version
             * @default 1.7
             * @enum {string}
             */
            schema_version?: "1.0" | "1.1" | "1.2" | "1.3" | "1.4" | "1.5" | "1.6" | "1.7";
            /**
             * Request Id
             * Format: uuid
             * @description Generated by the browser; same id = same request
             */
            request_id: string;
            /**
             * Previous Request Id
             * @description Changing an earlier request: its quotes get a new version
             * @default null
             */
            previous_request_id?: string | null;
            /**
             * Replaces Quote No
             * @description Changing an earlier quote (phase 9): the request behind this quote number is replaced; its quotes get a new version
             * @default null
             */
            replaces_quote_no?: string | null;
            /**
             * Customer Reference
             * @default null
             */
            customer_reference?: string | null;
            /** @default null */
            guest?: components["schemas"]["Guest"] | null;
            pickup: components["schemas"]["Pickup"];
            delivery: components["schemas"]["Delivery"];
            /** Service Levels */
            service_levels?: ("STANDARD" | "EXPRESS" | "FIXED_DAY" | "FIXED_TIME")[];
            /**
             * Fixed Date
             * @description Needed for FIXED_DAY / FIXED_TIME
             * @default null
             */
            fixed_date?: string | null;
            /**
             * Fixed Time
             * @default null
             */
            fixed_time?: string | null;
            extras?: components["schemas"]["Extras"];
            /**
             * Dedicated Truck
             * @default false
             */
            dedicated_truck?: boolean;
            /**
             * Temperature Controlled
             * @default false
             */
            temperature_controlled?: boolean;
            /** @default null */
            adr?: components["schemas"]["Adr"] | null;
            /**
             * Goods Value Eur
             * @default null
             */
            goods_value_eur?: number | string | null;
            /**
             * Insurance Requested
             * @default false
             */
            insurance_requested?: boolean;
            /** Lines */
            lines?: components["schemas"]["GoodsLine"][];
            /**
             * Notes
             * @default null
             */
            notes?: string | null;
            /**
             * Terms Accepted
             * @default false
             */
            terms_accepted?: boolean;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    health_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Health"];
                };
            };
        };
    };
    ready_ready_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Ready"];
                };
            };
        };
    };
    get_postcode_api_v1_postcodes__plz__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description German postcode, 5 digits */
                plz: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PostcodeInfo"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_form_options_api_v1_reference_form_options_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FormOptions"];
                };
            };
        };
    };
    get_company_api_v1_reference_company_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CompanyProfile"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_terms_api_v1_reference_terms_get: {
        parameters: {
            query?: {
                /** @description Language of the terms */
                lang?: "de" | "en";
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuoteTerms"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    post_preview_measures_api_v1_preview_measures_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreviewMeasuresBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreviewMeasures"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_pickup_dates_api_v1_reference_pickup_dates_get: {
        parameters: {
            query?: {
                /** @description Pickup postcode */
                plz?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PickupDates"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_location_search_api_v1_locations_search_get: {
        parameters: {
            query: {
                /** @description Postcode (2-5 digits) or place */
                q: string;
                /** @description Language of the page (state names stay German) */
                lang?: "de" | "en";
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LocationSearch"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_location_postcodes_api_v1_locations_postcodes_get: {
        parameters: {
            query: {
                place: string;
                state?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LocationSearch"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_me_api_v1_me_get: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Me"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_quotes_api_v1_quotes_get: {
        parameters: {
            query?: {
                /** @description Only quotes in this state */
                status?: ("DRAFT" | "SHOWN" | "PENDING_APPROVAL" | "APPROVED" | "ACCEPTED" | "DECLINED" | "EXPIRED" | "WITHDRAWN") | null;
                limit?: number;
                offset?: number;
            };
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuoteList"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_quote_api_v1_quotes_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
                /** @description Language of price line texts: de (default) or en */
                "accept-language"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["QuoteRequestBody"];
            };
        };
        responses: {
            /** @description Replay: the same request was answered before */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuoteResponse"];
                };
            };
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuoteResponse"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_quote_api_v1_quotes__quote_no__get: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
                /** @description Language of price line texts: de (default) or en */
                "accept-language"?: string | null;
            };
            path: {
                /** @description Quote number, e.g. Q-2026-000123 */
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuoteDetail"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    accept_quote_api_v1_quotes__quote_no__accept_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                /** @description Quote number, e.g. Q-2026-000123 */
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AcceptBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ActionResult"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    decline_quote_api_v1_quotes__quote_no__decline_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                /** @description Quote number, e.g. Q-2026-000123 */
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeclineBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ActionResult"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_quote_request_api_v1_quotes__quote_no__request_get: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                /** @description Quote number, e.g. Q-2026-000123 */
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The stored request as a request body */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuoteRequestBody"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    download_quote_api_v1_quotes__quote_no___kind__get: {
        parameters: {
            query?: {
                /** @description Default: Accept-Language */
                lang?: ("de" | "en") | null;
            };
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
                /** @description Language of price line texts: de (default) or en */
                "accept-language"?: string | null;
            };
            path: {
                kind: "pdf" | "xlsx";
                /** @description Quote number, e.g. Q-2026-000123 */
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The document (PDF or Excel), as attachment */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/pdf": unknown;
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": unknown;
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_guest_request_api_v1_guest_requests__token__get: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
                /** @description Language of price line texts: de (default) or en */
                "accept-language"?: string | null;
            };
            path: {
                /** @description Private token of the guest link */
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GuestRequest"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    accept_guest_request_api_v1_guest_requests__token__quotes__quote_no__accept_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                /** @description Private token of the guest link */
                token: string;
                /** @description Quote number, e.g. Q-2026-000123 */
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AcceptBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ActionResult"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    decline_guest_request_api_v1_guest_requests__token__quotes__quote_no__decline_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                /** @description Private token of the guest link */
                token: string;
                /** @description Quote number, e.g. Q-2026-000123 */
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeclineBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ActionResult"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    download_guest_request_api_v1_guest_requests__token__quotes__quote_no___kind__get: {
        parameters: {
            query?: {
                /** @description Default: Accept-Language */
                lang?: ("de" | "en") | null;
            };
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
                /** @description Language of price line texts: de (default) or en */
                "accept-language"?: string | null;
            };
            path: {
                kind: "pdf" | "xlsx";
                /** @description Private token of the guest link */
                token: string;
                /** @description Quote number, e.g. Q-2026-000123 */
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The document (PDF or Excel), as attachment */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/pdf": unknown;
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": unknown;
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_guest_quote_api_v1_guest_quotes__token__get: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
                /** @description Language of price line texts: de (default) or en */
                "accept-language"?: string | null;
            };
            path: {
                /** @description Private token of the guest link */
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QuoteDetail"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    accept_guest_quote_api_v1_guest_quotes__token__accept_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                /** @description Private token of the guest link */
                token: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AcceptBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ActionResult"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    decline_guest_quote_api_v1_guest_quotes__token__decline_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                /** @description Private token of the guest link */
                token: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeclineBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ActionResult"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    download_guest_quote_api_v1_guest_quotes__token___kind__get: {
        parameters: {
            query?: {
                /** @description Default: Accept-Language */
                lang?: ("de" | "en") | null;
            };
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
                /** @description Language of price line texts: de (default) or en */
                "accept-language"?: string | null;
            };
            path: {
                kind: "pdf" | "xlsx";
                /** @description Private token of the guest link */
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The document (PDF or Excel), as attachment */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/pdf": unknown;
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": unknown;
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_summary_api_v1_analyst_summary_get: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnalystSummary"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_queue_api_v1_analyst_queue_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnalystQueue"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_analyst_quote_api_v1_analyst_quotes__quote_no__get: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
                /** @description Language of price line texts: de (default) or en */
                "accept-language"?: string | null;
            };
            path: {
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnalystQuoteDetail"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    get_analyst_request_api_v1_analyst_requests__request_id__get: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                request_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnalystQuoteView"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    approve_quote_api_v1_analyst_quotes__quote_no__approve_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["ApproveBody"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ActionResult"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reject_quote_api_v1_analyst_quotes__quote_no__reject_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RejectBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ActionResult"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reprice_quote_api_v1_analyst_quotes__quote_no__reprice_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                quote_no: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ActionResult"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    status_api_v1_admin_status_get: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminStatus"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    refresh_cache_api_v1_admin_cache_refresh_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CacheRefresh"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    list_users_api_v1_admin_users_get: {
        parameters: {
            query?: {
                status?: ("ACTIVE" | "PENDING" | "BLOCKED") | null;
                limit?: number;
                offset?: number;
            };
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUserList"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    link_user_api_v1_admin_users__user_id__link_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LinkCustomerBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUser"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    set_role_api_v1_admin_users__user_id__role_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SetRoleBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUser"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    block_user_api_v1_admin_users__user_id__block_post: {
        parameters: {
            query?: never;
            header?: {
                /** @description Bearer access token from Keycloak; none = guest */
                authorization?: string | null;
            };
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AdminUser"];
                };
            };
            /** @description No login */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not allowed */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not found (or not yours) */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Not possible in the quote's state */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Invalid input */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Rate limit reached (Retry-After) */
            429: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
}
