import { Anchor } from '@mantine/core';
import { Link } from 'react-router';

/** "← Back" as a real link to a fixed page (not only the browser history), decision 124. */
export function BackLink({ to, label, state }: { to: string; label: string; state?: unknown }) {
  return (
    <Anchor component={Link} to={to} state={state} data-testid="back">
      ← {label}
    </Anchor>
  );
}
