import { chakra } from '@chakra-ui/react';

interface FormattedErrorProps {
  keywords: string[];
  message: string;
}

type FormatError = string | JSX.Element;

function formatError(text: string, values: string[], regex: RegExp): FormatError[] | FormatError {
  if (!values.length) {
    return text;
  }

  const parts = text.split(regex);

  return parts.reduce((prev, current, i) => {
    if (!i) {
      return [current];
    }

    return prev.concat(
      values.includes(current) ? (
        // biome-ignore lint/suspicious/noArrayIndexKey: the parts of a message never change order.
        <strong key={i + current}>{current}</strong>
      ) : (
        current
      ),
    );
  }, [] as FormatError[]);
}

/**
 * Match any of `keywords` literally. A keyword can be what the visitor typed, such as
 * `eth[`, which is not a valid regular expression.
 */
function keywordPattern(keywords: string[]): RegExp {
  const literals = keywords.map(kw => kw.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  return new RegExp(`(${literals.join('|')})`, 'gi');
}

export const FormattedError = (props: FormattedErrorProps): JSX.Element => {
  const { message } = props;
  // An empty keyword would match between every two characters.
  const keywords = props.keywords.filter(kw => kw !== '');
  const things = formatError(message, keywords, keywordPattern(keywords));
  return (
    <chakra.span fontWeight={keywords.length === 0 ? 'bold' : undefined}>
      {keywords.length !== 0 ? things : message}
    </chakra.span>
  );
};
