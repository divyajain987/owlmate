import { ComingSoon } from "@/components/soon";

export default function WrittenPage() {
  return (
    <ComingSoon
      title="Written answers"
      summary="Practise short and long answers, and get marks and feedback on what you wrote."
      phase="Phase 3 · AI layer"
      audience="students"
      bullets={[
        "Answer short, long and source-based questions in your own words.",
        "Get marks for each point in the marking scheme, with partial credit and a one-line comment.",
        "Marks are labelled 'suggested' and a parent can change them.",
        "The grader is tested against a teacher's marks before it is switched on.",
      ]}
    />
  );
}
