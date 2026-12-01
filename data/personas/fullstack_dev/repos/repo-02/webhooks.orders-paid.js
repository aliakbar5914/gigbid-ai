// app/routes/webhooks.orders-paid.js  (synthetic sample code, Remix Shopify app template)
import { authenticate } from "../shopify.server";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";
import { GetObjectCommand, S3Client } from "@aws-sdk/client-s3";
import db from "../db.server";

const s3 = new S3Client({});
const MAX_DOWNLOADS = 5;

export const action = async ({ request }) => {
  const { shop, payload } = await authenticate.webhook(request); // HMAC verified here
  for (const line of payload.line_items) {
    const files = await db.productFile.findMany({ where: { shop, productId: String(line.product_id) } });
    for (const f of files) {
      const url = await getSignedUrl(s3, new GetObjectCommand({ Bucket: f.bucket, Key: f.key }),
                                     { expiresIn: 60 * 60 * 24 * 7 });
      await db.downloadGrant.upsert({
        where: { orderId_fileId: { orderId: String(payload.id), fileId: f.id } },
        create: { orderId: String(payload.id), fileId: f.id, url, remaining: MAX_DOWNLOADS },
        update: {},
      });
    }
  }
  return new Response();
};
