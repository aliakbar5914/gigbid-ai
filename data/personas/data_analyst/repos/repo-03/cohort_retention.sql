-- cohort_retention.sql  (synthetic sample code)
with first_loan as (
    select customer_id,
           date_trunc('month', min(disbursed_at)) as cohort_month,
           (array_agg(channel order by disbursed_at))[1] as channel
    from loans
    group by customer_id
),
activity as (
    select l.customer_id, f.cohort_month, f.channel,
           (extract(year from age(date_trunc('month', l.disbursed_at), f.cohort_month)) * 12
            + extract(month from age(date_trunc('month', l.disbursed_at), f.cohort_month)))::int
               as months_since,
           l.status
    from loans l join first_loan f using (customer_id)
)
select cohort_month, channel, months_since,
       count(distinct customer_id)                                        as active_customers,
       count(distinct customer_id) filter (where status = 'repaid')       as repaying_customers,
       round(count(distinct customer_id)::numeric
             / first_value(count(distinct customer_id)) over w, 3)        as retention_rate
from activity
group by cohort_month, channel, months_since
window w as (partition by cohort_month, channel order by months_since)
order by cohort_month, channel, months_since
