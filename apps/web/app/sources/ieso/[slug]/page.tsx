import { redirect } from "next/navigation";

export default function IesoDatasetRedirect({ params }: { params: { slug: string } }) {
  redirect(`/admin/sources/ieso/${params.slug}`);
}
