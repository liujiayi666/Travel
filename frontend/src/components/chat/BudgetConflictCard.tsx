import type { Interrupt } from "@ag-ui/core";

import { Button } from "@/components/common/Button";
import styles from "./Chat.module.css";

interface BudgetConflictCardProps {
  interrupt: Interrupt;
  onResolve: (
    interruptId: string,
    status: "resolved" | "cancelled",
    payload?: unknown,
  ) => void | Promise<boolean>;
}

const getMetadataString = (
  metadata: Record<string, unknown> | undefined,
  key: string,
) => {
  const value = metadata?.[key];
  return typeof value === "string" && value.trim().length > 0
    ? value
    : null;
};

const formatAmount = (
  value: string,
  currency: string | null,
) => (currency ? `${value} ${currency}` : value);

export const BudgetConflictCard = ({
  interrupt,
  onResolve,
}: BudgetConflictCardProps) => {
  const metadata = interrupt.metadata as
    | Record<string, unknown>
    | undefined;
  const budget = getMetadataString(metadata, "budget");
  const estimatedTotal = getMetadataString(
    metadata,
    "estimated_total",
  );
  const overBy = getMetadataString(metadata, "over_by");
  const currency = getMetadataString(metadata, "currency");
  const titleId = `budget-conflict-title-${interrupt.id}`;

  const resolve = (
    status: "resolved" | "cancelled",
    payload?: unknown,
  ) => {
    void onResolve(interrupt.id, status, payload);
  };

  return (
    <section
      className={styles.interruptCard}
      aria-labelledby={titleId}
    >
      <div className={styles.interruptHeader}>
        <strong id={titleId} className={styles.interruptTitle}>
          Budget decision required
        </strong>
        <p className={styles.interruptMessage}>
          {interrupt.message ??
            "This plan exceeds your budget. Choose how to continue."}
        </p>
      </div>

      {(budget !== null ||
        estimatedTotal !== null ||
        overBy !== null) && (
        <dl className={styles.interruptFacts}>
          {budget !== null && (
            <div className={styles.interruptFact}>
              <dt>Your budget</dt>
              <dd>{formatAmount(budget, currency)}</dd>
            </div>
          )}
          {estimatedTotal !== null && (
            <div className={styles.interruptFact}>
              <dt>Estimated total</dt>
              <dd>{formatAmount(estimatedTotal, currency)}</dd>
            </div>
          )}
          {overBy !== null && (
            <div className={styles.interruptFact}>
              <dt>Over budget</dt>
              <dd>{formatAmount(overBy, currency)}</dd>
            </div>
          )}
        </dl>
      )}

      <div className={styles.interruptActions}>
        <Button
          variant="primary"
          size="sm"
          disabled={estimatedTotal === null}
          onClick={() =>
            resolve("resolved", {
              action: "raise_budget",
              new_budget: estimatedTotal,
            })
          }
        >
          {estimatedTotal === null
            ? "Increase budget"
            : `Use ${formatAmount(estimatedTotal, currency)}`}
        </Button>
        <Button
          variant="secondary"
          size="sm"
          onClick={() =>
            resolve("resolved", {
              action: "keep_budget",
            })
          }
        >
          Keep budget
        </Button>
        <Button
          variant="danger"
          size="sm"
          onClick={() => resolve("cancelled")}
        >
          Cancel
        </Button>
      </div>
    </section>
  );
};
