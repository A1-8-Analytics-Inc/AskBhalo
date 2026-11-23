import { redirect } from "next/navigation";

export default function GlossaryTermRedirect({ params }: { params: { slug: string } }) {
  redirect(`/admin/glossary/${params.slug}`);
}
