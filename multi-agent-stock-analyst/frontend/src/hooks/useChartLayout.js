import { useEffect, useMemo, useState } from "react";

/*
  Layout settings for Recharts charts that adapt to the screen size.

  Usage inside a component:
      const chart = useChartLayout();
      <ResponsiveContainer width="100%" height={chart.height(420)}>
          <LineChart data={data} margin={chart.margin}>
              <XAxis dataKey="date" minTickGap={chart.minTickGap}
                     tickFormatter={chart.xTick} />
              <YAxis width={chart.yAxisWidth} />
              <Legend wrapperStyle={chart.legendStyle} />
*/

const PHONE_QUERY = "(max-width: 640px)";

const shortDate = (value) => {
    const date = new Date(`${value}T00:00:00`);

    if (Number.isNaN(date.getTime())) return value;

    return date.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
};

export default function useChartLayout() {
    const [isPhone, setIsPhone] = useState(
        () =>
            typeof window !== "undefined" &&
            typeof window.matchMedia === "function" &&
            window.matchMedia(PHONE_QUERY).matches
    );

    useEffect(() => {
        if (typeof window.matchMedia !== "function") return undefined;

        const query = window.matchMedia(PHONE_QUERY);
        const update = (event) => setIsPhone(event.matches);

        setIsPhone(query.matches);
        query.addEventListener("change", update);

        return () => query.removeEventListener("change", update);
    }, []);

    return useMemo(
        () => ({
            isPhone,

            // Shorter charts on phones, never below 220px
            height: (desktopHeight) =>
                isPhone
                    ? Math.max(Math.round(desktopHeight * 0.62), 220)
                    : desktopHeight,

            margin: isPhone
                ? { top: 12, right: 6, left: 0, bottom: 4 }
                : { top: 20, right: 30, left: 10, bottom: 10 },

            yAxisWidth: isPhone ? 42 : 60,
            minTickGap: isPhone ? 48 : 35,

            // "2026-12-18" becomes "18 Dec" on phones
            xTick: isPhone ? shortDate : undefined,

            legendStyle: isPhone
                ? { paddingTop: 4, fontSize: 11, lineHeight: "16px" }
                : { paddingTop: "10px" },

            // Less padding around a chart card on phones
            containerStyle: isPhone ? { padding: "14px 8px" } : {}
        }),
        [isPhone]
    );
}