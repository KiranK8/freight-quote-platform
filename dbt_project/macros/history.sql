{#
  Price history outlier rule (decision 71): a value is an outlier only in a lane group with
  at least outlier_min_lane_n usable shipments, and only if it is more than
  outlier_mad_factor x MAD AND more than outlier_min_deviation_pct percent away from the
  group median. d = row with abs_deviation and lane_median, g = group with mad and lane_n.
#}
{% macro outlier_condition(d, g) -%}
({{ g }}.lane_n >= {{ var('outlier_min_lane_n') }}
 and {{ g }}.mad > 0
 and {{ d }}.abs_deviation > {{ var('outlier_mad_factor') }} * {{ g }}.mad::numeric
 and {{ d }}.abs_deviation > {{ var('outlier_min_deviation_pct') }} / 100.0 * abs({{ d }}.lane_median::numeric))
{%- endmacro %}
