import { redirect } from "next/navigation";

export default function MetricDetailRedirect({ params }: { params: { slug: string } }) {
  redirect(`/admin/metrics/${params.slug}`);
}
