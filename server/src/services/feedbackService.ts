import { MealType, PortionSize, WasteObservation } from '@prisma/client';
import { prisma } from '../config/db';
import { AppError } from '../middleware/error';
import { createNotification } from './notificationService';

export async function submitMealFeedback(
  studentProfileId: string,
  data: {
    providerId: string;
    mealType: MealType;
    dishName: string;
    rating: number;
    tasteRating: number;
    portionSize: PortionSize;
    hadLeftover: boolean;
    leftoverQuantityKg?: number | null;
    wasteObservation: WasteObservation;
    suggestion?: string | null;
  }
) {
  const provider = await prisma.providerProfile.findUnique({
    where: { id: data.providerId },
    include: { user: true },
  });

  if (!provider) {
    throw new AppError('The specified food provider was not found.', 404);
  }

  const feedback = await prisma.mealFeedback.create({
    data: {
      studentId: studentProfileId,
      providerId: data.providerId,
      mealType: data.mealType,
      dishName: data.dishName.trim(),
      rating: data.rating,
      tasteRating: data.tasteRating,
      portionSize: data.portionSize,
      hadLeftover: data.hadLeftover,
      leftoverQuantityKg: data.leftoverQuantityKg ? Number(data.leftoverQuantityKg) : null,
      wasteObservation: data.wasteObservation,
      suggestion: data.suggestion ? data.suggestion.trim() : null,
    },
    include: {
      student: { select: { fullName: true, college: true } },
      provider: { select: { organizationName: true } },
    },
  });

  // Notify provider
  await createNotification({
    userId: provider.userId,
    title: 'New Student Meal Feedback',
    message: `${feedback.student.fullName} submitted feedback for ${data.mealType.toLowerCase()} (${data.dishName}) with a rating of ${data.rating}/5.`,
    link: '/provider/feedback',
  });

  return feedback;
}

export async function getProviderFeedback(
  providerProfileId: string,
  filters?: {
    mealType?: MealType;
    dishName?: string;
    startDate?: string;
    endDate?: string;
  }
) {
  const where: any = { providerId: providerProfileId };

  if (filters?.mealType) {
    where.mealType = filters.mealType;
  }

  if (filters?.dishName) {
    where.dishName = { contains: filters.dishName, mode: 'insensitive' };
  }

  if (filters?.startDate || filters?.endDate) {
    where.createdAt = {};
    if (filters.startDate) where.createdAt.gte = new Date(filters.startDate);
    if (filters.endDate) where.createdAt.lte = new Date(filters.endDate);
  }

  const feedbacks = await prisma.mealFeedback.findMany({
    where,
    include: {
      student: { select: { fullName: true, college: true } },
    },
    orderBy: { createdAt: 'desc' },
  });

  // Aggregate stats
  const total = feedbacks.length;
  const avgRating = total > 0 ? feedbacks.reduce((acc, f) => acc + f.rating, 0) / total : 0;
  const avgTaste = total > 0 ? feedbacks.reduce((acc, f) => acc + f.tasteRating, 0) / total : 0;

  // Portion distribution
  const portionCounts = {
    TOO_LITTLE: feedbacks.filter((f) => f.portionSize === PortionSize.TOO_LITTLE).length,
    JUST_RIGHT: feedbacks.filter((f) => f.portionSize === PortionSize.JUST_RIGHT).length,
    TOO_MUCH: feedbacks.filter((f) => f.portionSize === PortionSize.TOO_MUCH).length,
  };

  // Waste observations
  const wasteObservationCounts = {
    NONE: feedbacks.filter((f) => f.wasteObservation === WasteObservation.NONE).length,
    LITTLE: feedbacks.filter((f) => f.wasteObservation === WasteObservation.LITTLE).length,
    A_LOT: feedbacks.filter((f) => f.wasteObservation === WasteObservation.A_LOT).length,
    NOT_SURE: feedbacks.filter((f) => f.wasteObservation === WasteObservation.NOT_SURE).length,
  };

  // Meal ratings
  const ratingsByMeal: Record<string, { count: number; totalRating: number }> = {};
  for (const f of feedbacks) {
    if (!ratingsByMeal[f.mealType]) ratingsByMeal[f.mealType] = { count: 0, totalRating: 0 };
    ratingsByMeal[f.mealType].count += 1;
    ratingsByMeal[f.mealType].totalRating += f.rating;
  }

  const mealTypeAverages = Object.entries(ratingsByMeal).map(([mealType, val]) => ({
    mealType,
    count: val.count,
    averageRating: Number((val.totalRating / val.count).toFixed(2)),
  }));

  return {
    feedbacks,
    summary: {
      totalFeedback: total,
      averageRating: Number(avgRating.toFixed(2)),
      averageTasteRating: Number(avgTaste.toFixed(2)),
      portionCounts,
      wasteObservationCounts,
      mealTypeAverages,
    },
  };
}

export async function getStudentFeedbackHistory(studentProfileId: string) {
  return await prisma.mealFeedback.findMany({
    where: { studentId: studentProfileId },
    include: {
      provider: { select: { id: true, organizationName: true, address: true } },
    },
    orderBy: { createdAt: 'desc' },
  });
}

export async function getStudentImpact(studentProfileId: string) {
  const feedbacks = await prisma.mealFeedback.findMany({
    where: { studentId: studentProfileId },
  });

  const totalReviews = feedbacks.length;
  const zeroWasteMeals = feedbacks.filter((f) => !f.hadLeftover && f.wasteObservation === WasteObservation.NONE).length;
  const recordedLeftoversKg = feedbacks.reduce(
    (acc, f) => acc + (f.leftoverQuantityKg ? Number(f.leftoverQuantityKg) : 0),
    0
  );

  // Approximate CO2 emissions saved: ~2.5 kg CO2e per kg food waste avoided
  const estimatedCo2SavedKg = Number((zeroWasteMeals * 0.35 * 2.5).toFixed(2));

  return {
    totalReviews,
    zeroWasteMeals,
    recordedLeftoversKg: Number(recordedLeftoversKg.toFixed(2)),
    estimatedCo2SavedKg,
    sustainabilityScore: Math.min(100, Math.round(totalReviews * 10 + zeroWasteMeals * 15)),
  };
}

export async function getAllProviders() {
  return await prisma.providerProfile.findMany({
    select: {
      id: true,
      organizationName: true,
      organizationType: true,
      address: true,
      contactNumber: true,
    },
    orderBy: { organizationName: 'asc' },
  });
}
