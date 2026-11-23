import { redirect } from "next/navigation";

export default function InternalApisRedirect() {
  redirect("/admin/docs");
}
