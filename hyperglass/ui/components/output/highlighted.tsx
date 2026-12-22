import { Badge } from '@chakra-ui/react';
import type React from 'react';
import { memo } from 'react';
import isEqual from 'react-fast-compare';
import { Tooltip } from '~/elements';

import type { Highlight as HighlightConfig } from '~/types';

interface HighlightedProps {
  patterns: HighlightConfig[];
  children: string;
}

interface HighlightProps {
  label: string | null;
  colorScheme: string;
  children: React.ReactNode;
}

const Highlight = (props: HighlightProps): JSX.Element => {
  const { colorScheme, label, children } = props;
  // The tooltip has the colors of a solid button of the same color scheme.
  return (
    <Tooltip
      content={label}
      disabled={!label}
      showArrow
      contentProps={{
        colorPalette: colorScheme,
        color: 'colorPalette.contrast',
        css: { '--tooltip-bg': 'colors.colorPalette.solid' },
      }}
    >
      <Badge colorPalette={colorScheme}>{children}</Badge>
    </Tooltip>
  );
};

/**
 * Compile a configured pattern, or return `null` if this browser does not accept it: the
 * backend can't check JavaScript's syntax, which differs from Python's.
 */
function compile(pattern: string): RegExp | null {
  try {
    return new RegExp(pattern, 'gm');
  } catch (error) {
    console.error(`Invalid 'web.highlight' pattern '${pattern}'`, error);
    return null;
  }
}

/** Highlight each match of a pattern in text, whatever groups the pattern has. */
function highlight(
  text: string,
  config: HighlightConfig,
  regex: RegExp,
  part: number,
): React.ReactNode[] {
  const result: React.ReactNode[] = [];
  let end = 0;
  for (const match of text.matchAll(regex)) {
    if (match[0] === '') {
      continue;
    }
    result.push(
      text.slice(end, match.index),
      <Highlight
        key={`${config.pattern}-${part}-${match.index}`}
        label={config.label}
        colorScheme={config.color}
      >
        {match[0]}
      </Highlight>,
    );
    end = match.index + match[0].length;
  }
  return [...result, text.slice(end)];
}

const _Highlighted = (props: HighlightedProps): JSX.Element => {
  const { patterns, children } = props;
  let result: React.ReactNode[] = [children];

  for (const config of patterns) {
    const regex = compile(config.pattern);
    if (regex !== null) {
      // Text that an earlier pattern highlighted is left as it is.
      result = result.flatMap((part, index) =>
        typeof part === 'string' ? highlight(part, config, regex, index) : [part],
      );
    }
  }

  return <>{result}</>;
};

export const Highlighted = memo(_Highlighted, isEqual);
