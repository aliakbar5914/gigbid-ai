-- models/marts/fct_orders.sql  (synthetic sample code)
{{ config(materialized='incremental', unique_key='order_id') }}

with orders as (
    select * from {{ ref('stg_shopify__orders') }}
    {% if is_incremental() %}
    where updated_at > (select max(updated_at) from {{ this }})
    {% endif %}
),

refunds as (
    select order_id, sum(refund_amount) as refunded_amount
    from {{ ref('stg_shopify__refunds') }}
    group by 1
)

select
    o.order_id,
    o.customer_id,
    o.created_at::date                                   as order_date,
    o.subtotal_price - o.total_discounts                 as gross_revenue,
    coalesce(r.refunded_amount, 0)                       as refunded_amount,
    o.subtotal_price - o.total_discounts
        - coalesce(r.refunded_amount, 0)                 as net_revenue,
    row_number() over (partition by o.customer_id
                       order by o.created_at)            as customer_order_number,
    o.updated_at
from orders o
left join refunds r using (order_id)
where not o.is_test_order
