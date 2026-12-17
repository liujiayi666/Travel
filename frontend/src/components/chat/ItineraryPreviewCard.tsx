import { useId, useState } from "react";

import type { ItineraryPreviewArtifact } from "@/data-provider/Conversations";

import { ItineraryMapPreview } from "./ItineraryMapPreview";
import styles from "./ItineraryPreviewCard.module.css";

interface ItineraryPreviewCardProps {
  artifact: ItineraryPreviewArtifact;
}

const TIME_LABELS: Record<string, string> = {
  morning: "上午",
  afternoon: "下午",
  evening: "晚上",
  flexible: "灵活安排",
};

const formatMoney = (value: number, currency: string) => {
  try {
    return new Intl.NumberFormat("zh-CN", {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
    }).format(value);
  } catch {
    return `${currency} ${Math.round(value)}`;
  }
};

const mapStatusLabel = (artifact: ItineraryPreviewArtifact) => {
  switch (artifact.mapStatus) {
    case "ready":
      return "地点顺序示意 · 全部地点已定位";
    case "partial":
      return "地点顺序示意 · 部分地点待定位";
    case "unavailable":
      return "地图位置待解析 · 行程列表仍可使用";
  }
};

export const ItineraryPreviewCard = ({ artifact }: ItineraryPreviewCardProps) => {
  const baseId = useId();
  const [selectedDayNumber, setSelectedDayNumber] = useState(artifact.days[0]?.dayNumber ?? 1);
  const [activeStopId, setActiveStopId] = useState<string | null>(
    artifact.days[0]?.stops[0]?.id ?? null,
  );
  const [showAllDays, setShowAllDays] = useState(false);
  const selectedDay =
    artifact.days.find((day) => day.dayNumber === selectedDayNumber) ?? artifact.days[0];

  const selectDay = (dayNumber: number, firstStopId: string | null) => {
    setSelectedDayNumber(dayNumber);
    setActiveStopId(firstStopId);
  };

  return (
    <section className={styles.card} aria-label="行程预览">
      <header className={styles.header}>
        <div className={styles.identity}>
          <h3>{artifact.title}</h3>
          <p>
            {artifact.destination} · {artifact.days.length} 天
            {artifact.travelers ? ` · ${artifact.travelers} 人` : ""}
          </p>
        </div>
        <div className={styles.price}>
          <span>预计总费用</span>
          <strong>{formatMoney(artifact.estimatedTotal, artifact.currency)}</strong>
          {artifact.budget !== null && (
            <small>预算 {formatMoney(artifact.budget, artifact.currency)}</small>
          )}
        </div>
      </header>

      {artifact.warnings.length > 0 && (
        <details className={styles.warnings}>
          <summary>{artifact.warnings.length} 条行程提醒</summary>
          <ul>
            {artifact.warnings.map((warning) => (
              <li key={`${warning.code}-${warning.message}`}>{warning.message}</li>
            ))}
          </ul>
        </details>
      )}

      <div className={styles.dayTabs} role="tablist" aria-label="选择日期">
        {artifact.days.map((day) => {
          const selected = day.dayNumber === selectedDay.dayNumber;
          return (
            <button
              key={day.dayNumber}
              id={`${baseId}-tab-${day.dayNumber}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={`${baseId}-panel-${day.dayNumber}`}
              className={styles.dayTab}
              onClick={() => selectDay(day.dayNumber, day.stops[0]?.id ?? null)}
            >
              Day {day.dayNumber}
            </button>
          );
        })}
      </div>

      <div
        id={`${baseId}-panel-${selectedDay.dayNumber}`}
        className={styles.body}
        role="tabpanel"
        aria-labelledby={`${baseId}-tab-${selectedDay.dayNumber}`}
      >
        <div className={styles.timeline}>
          <div className={styles.dayHeading}>
            <span>Day {selectedDay.dayNumber}</span>
            <strong>{selectedDay.title}</strong>
          </div>
          <ol className={styles.stops}>
            {selectedDay.stops.map((stop) => {
              const active = stop.id === activeStopId;
              return (
                <li key={stop.id}>
                  <button
                    type="button"
                    className={styles.stop}
                    data-active={active}
                    aria-pressed={active}
                    onClick={() => setActiveStopId(stop.id)}
                  >
                    <span className={styles.stopNumber}>{stop.order}</span>
                    <span className={styles.stopContent}>
                      <small>{TIME_LABELS[stop.timeOfDay] ?? stop.timeOfDay}</small>
                      <strong>{stop.title}</strong>
                      {stop.locationLabel && <span>{stop.locationLabel}</span>}
                      {active && <span className={styles.stopDescription}>{stop.description}</span>}
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>

        <div className={styles.mapColumn}>
          <ItineraryMapPreview
            stops={selectedDay.stops}
            activeStopId={activeStopId}
            onSelectStop={setActiveStopId}
          />
        </div>
      </div>

      {showAllDays && (
        <div className={styles.allDays}>
          {artifact.days.map((day) => (
            <section key={day.dayNumber}>
              <div className={styles.dayHeading}>
                <span>Day {day.dayNumber}</span>
                <strong>{day.title}</strong>
              </div>
              <ol>
                {day.stops.map((stop) => (
                  <li key={stop.id}>
                    <span>{stop.order}</span>
                    <strong>{stop.title}</strong>
                    {stop.locationLabel && <small>{stop.locationLabel}</small>}
                  </li>
                ))}
              </ol>
            </section>
          ))}
        </div>
      )}

      <footer className={styles.footer}>
        <span>{mapStatusLabel(artifact)}</span>
        <button
          type="button"
          className={styles.expandButton}
          aria-expanded={showAllDays}
          onClick={() => setShowAllDays((expanded) => !expanded)}
        >
          {showAllDays ? "收起完整行程" : "查看完整行程"}
        </button>
      </footer>
    </section>
  );
};
