# subscription-webhooks (synthetic sample repo)

The webhook route from a Next.js membership portal. It verifies the Stripe signature, records
each event id so a retried delivery is processed once, and keeps the local subscription table in
sync (active, past_due, canceled). Failed invoices trigger the dunning email.
