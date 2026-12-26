import { ComingSoon } from "@/components/soon";

export default function OralPage() {
  return (
    <ComingSoon
      title="Ask Maa"
      summary="An oral practice partner that asks a question, listens to your answer, and gently asks you to say more."
      phase="Extras · Oral exam bot"
      audience="students"
      bullets={[
        "Type your answer, or speak it, as in a real oral test.",
        "If your answer is half right, it asks a follow-up instead of just saying 'wrong'.",
        "Choose a friendly tutor, a strict teacher or a 'Maa' style.",
        "Your parent sees a short summary of each session.",
      ]}
    />
  );
}
