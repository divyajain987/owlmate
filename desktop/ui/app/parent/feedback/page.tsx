"use client";

import { FeedbackForm } from "@/components/feedback-form";
import { PageHeader } from "@/components/ui";

export default function ParentFeedbackPage() {
  return (
    <>
      <PageHeader title="Send feedback" description="Tell us what works, what doesn't, and what you would like to see. Your message goes to the person who runs OwlMate, who can reply here. To report a wrong question, use the Incorrect button under that question." />
      <FeedbackForm />
    </>
  );
}
