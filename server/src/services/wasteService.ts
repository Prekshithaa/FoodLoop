import { MealType, WasteType } from '@prisma/client';
import { prisma } from '../config/db';

export async function createWasteRecord(
  providerProfileId: string,
  data: {
    wasteType: WasteType;
    mealType: MealType;
    dishName?: string | null;
    quantityKg: number;
    recordDate: string;
    notes?: string | null;
  }
) {
  return await prisma.wasteRecord.create({
    data: {
      providerId: providerProfileId,
      wasteType: data.wasteType,
      mealType: data.mealType,
      dishName: data.dishName ? data.dishName.trim() : null,
      quantityKg: Number(data.quantityKg),
      recordDate: new Date(data.recordDate),
      notes: data.notes ? data.notes.trim() : null,
    },
  });
}

export async function getWasteRecords(
  providerProfileId: string,
  filters?: {
    wasteType?: WasteType;
    mealType?: MealType;
    startDate?: string;
    endDate?: string;
  }
) {
  const where: any = { providerId: providerProfileId };

  if (filters?.wasteType) {
    where.wasteType = filters.wasteType;
  }

  if (filters?.mealType) {
    where.mealType = filters.mealType;
  }

  if (filters?.startDate || filters?.endDate) {
    where.recordDate = {};
    if (filters.startDate) where.recordDate.gte = new Date(filters.startDate);
    if (filters.endDate) where.recordDate.lte = new Date(filters.endDate);
  }

  const records = await prisma.wasteRecord.findMany({
    where,
    orderBy: [{ recordDate: 'desc' }, { createdAt: 'desc' }],
  });

  return records.map((r) => ({
    ...r,
    recordDate: r.recordDate.toISOString().split('T')[0],
    quantityKg: Number(r.quantityKg),
  }));
}

export async function getWasteAnalyticsSummary(providerProfileId: string) {
  const records = await prisma.wasteRecord.findMany({
    where: { providerId: providerProfileId },
    orderBy: { recordDate: 'asc' },
  });

  const parsed = records.map((r) => ({
    ...r,
    recordDateStr: r.recordDate.toISOString().split('T')[0],
    quantityKg: Number(r.quantityKg),
  }));

  const totalRecordedKg = parsed.reduce((acc, r) => acc + r.quantityKg, 0);
  const plateWasteKg = parsed
    .filter((r) => r.wasteType === WasteType.PLATE_WASTE)
    .reduce((acc, r) => acc + r.quantityKg, 0);
  const unservedSurplusKg = parsed
    .filter((r) => r.wasteType === WasteType.UNSERVED_SURPLUS)
    .reduce((acc, r) => acc + r.quantityKg, 0);

  // Group by meal
  const wasteByMeal: Record<string, number> = {};
  for (const r of parsed) {
    wasteByMeal[r.mealType] = (wasteByMeal[r.mealType] || 0) + r.quantityKg;
  }

  // Group by date
  const dailyTrendsMap: Record<string, { plateWaste: number; surplus: number; total: number }> = {};
  for (const r of parsed) {
    if (!dailyTrendsMap[r.recordDateStr]) {
      dailyTrendsMap[r.recordDateStr] = { plateWaste: 0, surplus: 0, total: 0 };
    }
    if (r.wasteType === WasteType.PLATE_WASTE) {
      dailyTrendsMap[r.recordDateStr].plateWaste += r.quantityKg;
    } else {
      dailyTrendsMap[r.recordDateStr].surplus += r.quantityKg;
    }
    dailyTrendsMap[r.recordDateStr].total += r.quantityKg;
  }

  const dailyTrends = Object.entries(dailyTrendsMap)
    .map(([date, vals]) => ({
      date,
      plateWasteKg: Number(vals.plateWaste.toFixed(2)),
      unservedSurplusKg: Number(vals.surplus.toFixed(2)),
      totalWasteKg: Number(vals.total.toFixed(2)),
    }))
    .sort((a, b) => a.date.localeCompare(b.date));

  // Recent period comparison (last 3 recorded dates vs previous 3 recorded dates)
  const uniqueDates = Array.from(new Set(parsed.map((r) => r.recordDateStr))).sort();
  let latestPeriodKg = 0;
  let previousPeriodKg = 0;
  let percentageChange: number | null = null;

  if (uniqueDates.length >= 2) {
    const latestDates = uniqueDates.slice(-3);
    const prevDates = uniqueDates.slice(-6, -3);

    latestPeriodKg = parsed
      .filter((r) => latestDates.includes(r.recordDateStr))
      .reduce((acc, r) => acc + r.quantityKg, 0);

    if (prevDates.length > 0) {
      previousPeriodKg = parsed
        .filter((r) => prevDates.includes(r.recordDateStr))
        .reduce((acc, r) => acc + r.quantityKg, 0);

      if (previousPeriodKg > 0) {
        percentageChange = Number(
          (((latestPeriodKg - previousPeriodKg) / previousPeriodKg) * 100).toFixed(1)
        );
      }
    }
  }

  return {
    totalRecordedKg: Number(totalRecordedKg.toFixed(2)),
    plateWasteKg: Number(plateWasteKg.toFixed(2)),
    unservedSurplusKg: Number(unservedSurplusKg.toFixed(2)),
    wasteByMeal: Object.entries(wasteByMeal).map(([mealType, quantityKg]) => ({
      mealType,
      quantityKg: Number(quantityKg.toFixed(2)),
    })),
    dailyTrends,
    comparison: {
      latestPeriodKg: Number(latestPeriodKg.toFixed(2)),
      previousPeriodKg: Number(previousPeriodKg.toFixed(2)),
      percentageChange,
    },
  };
}
