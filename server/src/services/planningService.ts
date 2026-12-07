import { MealType } from '@prisma/client';
import { prisma } from '../config/db';

export async function getMealPlanRecommendation(
  providerProfileId: string,
  params: {
    mealType: MealType;
    expectedStudents: number;
    portionSizeGrams: number;
  }
) {
  const portionGrams = Number(params.portionSizeGrams);
  const students = Number(params.expectedStudents);

  // 1. Portion-based calculation
  const plannedEstimateKg = Number(((students * portionGrams) / 1000).toFixed(2));

  // 2. Query historical data from MealHistory
  const historicalRecords = await prisma.mealHistory.findMany({
    where: {
      providerId: providerProfileId,
      mealType: params.mealType,
      actualAttendance: { gt: 0 },
    },
    orderBy: { mealDate: 'desc' },
  });

  const recordCount = historicalRecords.length;

  let historicalAveragePerStudentKg = 0;
  let historicalEstimateKg = 0;
  let avgPlateWasteRate = 0;
  let avgSurplusRate = 0;
  let explanation = '';
  let recommendations: string[] = [];

  if (recordCount > 0) {
    const totalActual = historicalRecords.reduce((acc, r) => acc + r.actualAttendance, 0);
    const totalPrepared = historicalRecords.reduce((acc, r) => acc + Number(r.preparedKg), 0);
    const totalPlate = historicalRecords.reduce((acc, r) => acc + Number(r.plateWasteKg), 0);
    const totalSurplus = historicalRecords.reduce((acc, r) => acc + Number(r.surplusKg), 0);

    historicalAveragePerStudentKg = Number((totalPrepared / totalActual).toFixed(4));
    historicalEstimateKg = Number((historicalAveragePerStudentKg * students).toFixed(2));

    avgPlateWasteRate = totalPrepared > 0 ? Number(((totalPlate / totalPrepared) * 100).toFixed(1)) : 0;
    avgSurplusRate = totalPrepared > 0 ? Number(((totalSurplus / totalPrepared) * 100).toFixed(1)) : 0;

    const diffKg = Number(Math.abs(historicalEstimateKg - plannedEstimateKg).toFixed(2));

    explanation = `FoodLoop analyzed ${recordCount} previous ${params.mealType.toLowerCase()} preparation records. ` +
      `Historical preparation averaged ${(historicalAveragePerStudentKg * 1000).toFixed(0)}g per attendee. ` +
      `For ${students} expected students, this suggests preparing ${historicalEstimateKg} kg (a ${diffKg} kg difference from the standard ${portionGrams}g portion plan). ` +
      `Historical records show an average plate waste rate of ${avgPlateWasteRate}% and unserved surplus rate of ${avgSurplusRate}%.`;

    if (avgSurplusRate > 15) {
      recommendations.push(`High unserved surplus (${avgSurplusRate}%): Consider preparing food in two staggered batches rather than cooking the entire quantity upfront.`);
    }
    if (avgPlateWasteRate > 10) {
      recommendations.push(`Significant plate waste (${avgPlateWasteRate}%): Consider reducing standard scoop/portion sizes and allowing voluntary second helpings.`);
    }
    if (diffKg > 5 && plannedEstimateKg > historicalEstimateKg) {
      recommendations.push(`Your planned portion (${portionGrams}g) is higher than historical consumption. Reducing by ${(diffKg / students * 1000).toFixed(0)}g per student would prevent ~${diffKg} kg of potential waste.`);
    }
  } else {
    // Standard institutional fallback baseline
    const standardBaselineGrams: Record<string, number> = {
      BREAKFAST: 300,
      LUNCH: 450,
      SNACKS: 200,
      DINNER: 450,
    };
    const defaultGrams = standardBaselineGrams[params.mealType] || 400;
    historicalAveragePerStudentKg = defaultGrams / 1000;
    historicalEstimateKg = Number((historicalAveragePerStudentKg * students).toFixed(2));

    explanation = `No historical ${params.mealType.toLowerCase()} meal records have been saved yet. ` +
      `Displaying standard institutional baseline (${defaultGrams}g per student = ${historicalEstimateKg} kg). ` +
      `Log daily meal preparations in Meal History to activate data-driven recommendations.`;

    recommendations.push('Record actual attendance and plate waste daily to calibrate accurate preparation formulas.');
  }

  return {
    mealType: params.mealType,
    expectedStudents: students,
    plannedPortionGrams: portionGrams,
    plannedEstimateKg,
    historicalEstimateKg,
    historicalAveragePerStudentGrams: Number((historicalAveragePerStudentKg * 1000).toFixed(0)),
    recordCount,
    avgPlateWasteRate,
    avgSurplusRate,
    differenceKg: Number(Math.abs(historicalEstimateKg - plannedEstimateKg).toFixed(2)),
    explanation,
    recommendations,
  };
}
