import z from "zod";

const decimalSchema = z
  .union([z.string(), z.number()])
  .transform((value) => Number(value))
  .pipe(z.number().finite());

const previewWarningSchema = z.object({
  code: z.string(),
  message: z.string(),
});

const itineraryCoordinateSchema = z.object({
  latitude: z.number(),
  longitude: z.number(),
});

const itineraryStopPreviewSchema = z
  .object({
    id: z.string(),
    order: z.number().int().positive(),
    time_of_day: z.string(),
    title: z.string(),
    description: z.string(),
    location_label: z.string().nullable().default(null),
    coordinate: itineraryCoordinateSchema.nullable().default(null),
  })
  .transform(({ time_of_day, location_label, ...rest }) => ({
    ...rest,
    timeOfDay: time_of_day,
    locationLabel: location_label,
  }));

export type ItineraryStopPreview = z.output<typeof itineraryStopPreviewSchema>;

const itineraryDayPreviewSchema = z
  .object({
    day_number: z.number().int().positive(),
    itinerary_date: z.string().nullable().default(null),
    title: z.string(),
    stops: z.array(itineraryStopPreviewSchema),
  })
  .transform(({ day_number, itinerary_date, ...rest }) => ({
    ...rest,
    dayNumber: day_number,
    itineraryDate: itinerary_date,
  }));

export type ItineraryDayPreview = z.output<typeof itineraryDayPreviewSchema>;

export const itineraryPreviewArtifactSchema = z
  .object({
    type: z.literal("itinerary_preview"),
    schema_version: z.literal(1),
    coordinate_system: z.literal("gcj02").default("gcj02"),
    map_status: z.union([z.literal("ready"), z.literal("partial"), z.literal("unavailable")]),
    title: z.string(),
    destination: z.string(),
    currency: z.string(),
    travelers: z.number().int().nullable().default(null),
    budget: decimalSchema.nullable().default(null),
    estimated_total: decimalSchema,
    warnings: z.array(previewWarningSchema).default([]),
    days: z.array(itineraryDayPreviewSchema).min(1),
  })
  .transform(({ schema_version, coordinate_system, map_status, estimated_total, ...rest }) => ({
    ...rest,
    schemaVersion: schema_version,
    coordinateSystem: coordinate_system,
    mapStatus: map_status,
    estimatedTotal: estimated_total,
  }));

export type ItineraryPreviewArtifact = z.output<typeof itineraryPreviewArtifactSchema>;
