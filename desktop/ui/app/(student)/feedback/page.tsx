"use client";

import { FeedbackForm } from "@/components/feedback-form";
import { PageHeader } from "@/components/ui";

export default function StudentFeedbackPage() {
  return (
    <>
      <PageHeader title="Tell us what you think" description="Is something confusing, broken, or missing? Do you have an idea? Write it here and your message goes to the person who runs OwlMate." />
      <FeedbackForm child />
    </>
  );
}
