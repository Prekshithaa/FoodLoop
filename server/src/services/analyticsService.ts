import { MealType, WasteType, SurplusStatus, RequestStatus } from '@prisma/client';
import { prisma } from '../config/db';

export async function getProviderAnalytics(
  providerProfileId: string,
  filters?: {
    startDate?: string;
    endDate?: string;
  }
) {
  const dateFilter: any = {};
  if (filters?.startDate) dateFilter.gte = new Date(filters.startDate);
  if (filters?.endDate) dateFilter.lte = new Date(filters.endDate);

  const hasDateFilter = Object.keys(dateFilter).length > 0;

  // 1. Meal History Aggregates
  const mealHistoryWhere: any = { providerId: providerProfileId };
  if (hasDateFilter) mealHistoryWhere.mealDate = dateFilter;

  const mealHistories = await prisma.mealHistory.findMany({
    where: mealHistoryWhere,
    orderBy: { mealDate: 'asc' },
  });

  const totalPreparedKg = mealHistories.reduce((acc, m) => acc + Number(m.preparedKg), 0);
  const totalConsumedKg = mealHistories.reduce((acc, m) => acc + Number(m.consumedKg), 0);
  const totalPlateWasteKg = mealHistories.reduce((acc, m) => acc + Number(m.plateWasteKg), 0);
  const totalUnservedSurplusKg = mealHistories.reduce((acc, m) => acc + Number(m.surplusKg), 0);
  const totalWasteKg = totalPlateWasteKg + totalUnservedSurplusKg;
  const wastePercentage = totalPreparedKg > 0 ? Number(((totalWasteKg / totalPreparedKg) * 100).toFixed(1)) : 0;

  // 2. Surplus Listings & Redistribution Stats
  const surplusWhere: any = { providerId: providerProfileId };
  if (hasDateFilter) surplusWhere.createdAt = dateFilter;

  const surplusListings = await prisma.surplusFood.findMany({
    where: surplusWhere,
    include: {
      foodRequests: {
        include: { pickupRecord: true },
      },
    },
  });

  const totalSurplusListedKg = surplusListings.reduce((acc, l) => acc + Number(l.totalQuantity), 0);
  const totalRemainingSurplusKg = surplusListings.reduce((acc, l) => acc + Number(l.quantityAvailable), 0);
  const totalSurplusRedistributedKg = Math.max(0, totalSurplusListedKg - totalRemainingSurplusKg);

  const allRequests = surplusListings.flatMap((l) => l.foodRequests);
  const totalRequestsCount = allRequests.length;
  const acceptedRequestsCount = allRequests.filter((r) => r.status === RequestStatus.ACCEPTED).length;
  const completedPickupsCount = allRequests.filter((r) => r.status === RequestStatus.COLLECTED).length;

  // 3. Feedback Stats
  const feedbackWhere: any = { providerId: providerProfileId };
  if (hasDateFilter) feedbackWhere.createdAt = dateFilter;

  const feedbacks = await prisma.mealFeedback.findMany({
    where: feedbackWhere,
  });

  const totalFeedbackCount = feedbacks.length;
  const averageStudentRating = totalFeedbackCount > 0
    ? Number((feedbacks.reduce((acc, f) => acc + f.rating, 0) / totalFeedbackCount).toFixed(2))
    : 0;

  // Most Wasted Dishes (from MealHistory and WasteRecords)
  const dishWasteMap: Record<string, number> = {};
  for (const m of mealHistories) {
    const dish = m.menu || 'Unnamed Meal';
    const waste = Number(m.plateWasteKg) + Number(m.surplusKg);
    dishWasteMap[dish] = (dishWasteMap[dish] || 0) + waste;
  }

  const mostWastedDishes = Object.entries(dishWasteMap)
    .map(([dish, wasteKg]) => ({ dish, wasteKg: Number(wasteKg.toFixed(2)) }))
    .sort((a, b) => b.wasteKg - a.wasteKg)
    .slice(0, 5);

  // Dish popularity / top rated dishes
  const dishRatingsMap: Record<string, { totalRating: number; count: number }> = {};
  for (const f of feedbacks) {
    const dish = f.dishName || 'General Meal';
    if (!dishRatingsMap[dish]) dishRatingsMap[dish] = { totalRating: 0, count: 0 };
    dishRatingsMap[dish].totalRating += f.rating;
    dishRatingsMap[dish].count += 1;
  }

  const popularDishes = Object.entries(dishRatingsMap)
    .map(([dish, data]) => ({
      dish,
      avgRating: Number((data.totalRating / data.count).toFixed(2)),
      reviewsCount: data.count,
    }))
    .sort((a, b) => b.avgRating - a.avgRating || b.reviewsCount - a.reviewsCount)
    .slice(0, 5);

  // Daily Trends for Charts
  const dailyTrends = mealHistories.map((m) => ({
    date: m.mealDate.toISOString().split('T')[0],
    mealType: m.mealType,
    preparedKg: Number(m.preparedKg),
    consumedKg: Number(m.consumedKg),
    plateWasteKg: Number(m.plateWasteKg),
    surplusKg: Number(m.surplusKg),
    totalWasteKg: Number((Number(m.plateWasteKg) + Number(m.surplusKg)).toFixed(2)),
    actualAttendance: m.actualAttendance,
  }));

  // Consumption by Meal Type
  const mealTypeMap: Record<string, { prepared: number; consumed: number; waste: number }> = {};
  for (const m of mealHistories) {
    if (!mealTypeMap[m.mealType]) mealTypeMap[m.mealType] = { prepared: 0, consumed: 0, waste: 0 };
    mealTypeMap[m.mealType].prepared += Number(m.preparedKg);
    mealTypeMap[m.mealType].consumed += Number(m.consumedKg);
    mealTypeMap[m.mealType].waste += Number(m.plateWasteKg) + Number(m.surplusKg);
  }

  const consumptionByMeal = Object.entries(mealTypeMap).map(([mealType, vals]) => ({
    mealType,
    preparedKg: Number(vals.prepared.toFixed(2)),
    consumedKg: Number(vals.consumed.toFixed(2)),
    wasteKg: Number(vals.waste.toFixed(2)),
  }));

  return {
    overview: {
      totalPreparedKg: Number(totalPreparedKg.toFixed(2)),
      totalConsumedKg: Number(totalConsumedKg.toFixed(2)),
      totalWasteKg: Number(totalWasteKg.toFixed(2)),
      totalPlateWasteKg: Number(totalPlateWasteKg.toFixed(2)),
      totalUnservedSurplusKg: Number(totalUnservedSurplusKg.toFixed(2)),
      wastePercentage,
      totalSurplusListedKg: Number(totalSurplusListedKg.toFixed(2)),
      totalSurplusRedistributedKg: Number(totalSurplusRedistributedKg.toFixed(2)),
      successfulPickupsCount: completedPickupsCount,
      totalRequestsCount,
      acceptedRequestsCount,
      totalFeedbackCount,
      averageStudentRating,
    },
    mostWastedDishes,
    popularDishes,
    dailyTrends,
    consumptionByMeal,
  };
}
