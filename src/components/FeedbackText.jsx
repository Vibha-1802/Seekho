export default function FeedbackText({ feedback }) {
  return (
    <>
      <p>{feedback.praise}</p>
      {feedback.tryText && <p className="try">{feedback.tryText}</p>}
      <p>{feedback.closer}</p>
    </>
  );
}
