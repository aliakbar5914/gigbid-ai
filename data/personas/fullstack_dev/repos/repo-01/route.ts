// app/api/stripe/webhook/route.ts  (synthetic sample code)
import Stripe from "stripe";
import { prisma } from "@/lib/prisma";
import { sendEmail } from "@/lib/email";

const stripe = new Stripe(process.env.STRIPE_SECRET_KEY!);

export async function POST(req: Request) {
  const sig = req.headers.get("stripe-signature")!;
  const event = stripe.webhooks.constructEvent(await req.text(), sig,
                                               process.env.STRIPE_WEBHOOK_SECRET!);
  // idempotency: Stripe retries deliveries, so remember every processed event id
  const seen = await prisma.stripeEvent.findUnique({ where: { id: event.id } });
  if (seen) return new Response("duplicate", { status: 200 });

  switch (event.type) {
    case "customer.subscription.updated":
    case "customer.subscription.deleted": {
      const sub = event.data.object as Stripe.Subscription;
      await prisma.membership.update({
        where: { stripeSubscriptionId: sub.id },
        data: { status: sub.status, currentPeriodEnd: new Date(sub.current_period_end * 1000) },
      });
      break;
    }
    case "invoice.payment_failed": {
      const inv = event.data.object as Stripe.Invoice;
      await sendEmail("payment-failed", inv.customer_email!, { amount: inv.amount_due });
      break;
    }
  }
  await prisma.stripeEvent.create({ data: { id: event.id, type: event.type } });
  return new Response("ok");
}
