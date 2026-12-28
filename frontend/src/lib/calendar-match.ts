import { isSameDay, parseISO } from "date-fns";
import type { CalendarFilterValue } from "@/components/calendar-filter";

/**
 * Universal helper to check if transaction date passes the CalendarFilter
 */
export function matchesCalendarFilter(
  dateStr: string,
  filter: CalendarFilterValue
): boolean {
  if (filter.preset === "all") return true;

  const date = parseISO(dateStr);

  // 1. Multiple Dates Check
  if (filter.selectedDates && filter.selectedDates.length > 0) {
    return filter.selectedDates.some((d) => isSameDay(d, date));
  }

  // 2. Single Day Check
  if (filter.singleDate && !filter.endDate) {
    return isSameDay(filter.singleDate, date);
  }

  // 3. Date Range Check
  if (filter.startDate && filter.endDate) {
    const s = new Date(filter.startDate);
    s.setHours(0, 0, 0, 0);
    const e = new Date(filter.endDate);
    e.setHours(23, 59, 59, 999);
    return date >= s && date <= e;
  }

  return true;
}
