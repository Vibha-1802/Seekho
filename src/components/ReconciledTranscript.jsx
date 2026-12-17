import { useState } from 'react';
import { confirmedText } from '../services/transcription/confirm.js';

const MAX_QUESTIONS = 3; // never ask her to check everything

export default function ReconciledTranscript({ result, onConfirm }) {
  const [answers, setAnswers] = useState({}); // token index -> chosen text
  const tokens = result.aligned_tokens;
  const questions = result.unresolved_segments.slice(0, MAX_QUESTIONS);

  const answer = (index, text) => {
    const next = { ...answers, [index]: text };
    setAnswers(next);
    onConfirm(confirmedText(tokens, next), next);
  };

  return (
    <>
      <div className="bubble coach">
        <p>
          {tokens.map((t) => {
            const text = answers[t.index] ?? t.selected;
            if (!text) return null;
            const unclear = t.uncertain && answers[t.index] === undefined;
            return <span key={t.index} className={unclear ? 'unclear' : undefined}>{text} </span>;
          })}
        </p>
      </div>
      {questions.map(({ tokenIndex, options }) => {
        const [first, second] = options;
        const shown = (w) => w.replace(/[.?!,।]+$/u, '');
        const both = options.filter(Boolean).length === 2;
        const choices = both
          ? [[`“${shown(first)}”`, first], [`“${shown(second)}”`, second]]
          : [['Yes', first], ['No', '']];
        return (
          <fieldset className="question-card" key={tokenIndex}>
            <legend className="sr-only">Check one word</legend>
            <p>
              I want to make sure I heard you correctly.{' '}
              {both ? <>Did you say “{shown(first)}” or “{shown(second)}”?</> : <>Did you say “{shown(first)}” {near(tokens, tokenIndex)}?</>}
            </p>
            <div className="actions">
              {choices.map(([label, value]) => (
                <button key={label} type="button" className="secondary" aria-pressed={answers[tokenIndex] === value} onClick={() => answer(tokenIndex, value)}>
                  {label}
                </button>
              ))}
            </div>
          </fieldset>
        );
      })}
    </>
  );
}

function near(tokens, index) {
  const before = tokens.slice(0, index).filter((t) => t.selected).at(-1);
  return before ? `after “${before.selected.replace(/[.?!,।]+$/u, '')}”` : 'at the start';
}
