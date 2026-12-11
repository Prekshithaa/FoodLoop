import axios from 'axios';
import { MealType } from '@prisma/client';
import { ENV } from '../config/env';
import { prisma } from '../config/db';

const mlServiceRequestConfig = (timeout: number) => ({
  timeout,
  headers: ENV.ML_SERVICE_API_KEY
    ? { 'X-FoodLoop-Service-Key': ENV.ML_SERVICE_API_KEY }
    : {},
});

export async function predictDemandWithML(params: {
  providerProfileId: string;
  mealType: MealType;
  expectedStudents: number;
  dayOfWeek?: number;
  dishName?: string;
}) {
  // Query historical records for this provider to send to the ML service
  const histories = await prisma.mealHistory.findMany({
    where: {
      providerId: params.providerProfileId,
      actualAttendance: { gt: 0 },
    },
    orderBy: { mealDate: 'desc' },
    take: 50,
  });

  const payload = {
    expectedStudents: Number(params.expectedStudents),
    mealType: params.mealType,
    dayOfWeek: params.dayOfWeek ?? new Date().getDay(),
    dishName: params.dishName || null,
    historicalRecords: histories.map((h) => ({
      mealDate: h.mealDate.toISOString().split('T')[0],
      mealType: h.mealType,
      menu: h.menu,
      expectedStudents: h.expectedAttendance,
      actualStudents: h.actualAttendance,
      preparedKg: Number(h.preparedKg),
      plateWasteKg: Number(h.plateWasteKg),
      surplusKg: Number(h.surplusKg),
      consumedKg: Number(h.consumedKg),
      notes: h.notes,
    })),
  };

  try {
    const response = await axios.post(
      `${ENV.ML_SERVICE_URL}/api/ml/predict-demand`, payload, mlServiceRequestConfig(5000)
    );
    return response.data;
  } catch (error: any) {
    console.warn(`[ML Service Warning] Unable to reach ML service at ${ENV.ML_SERVICE_URL}: ${error.message}. Using statistical fallback.`);

    // Statistical fallback
    const portionWeights: Record<string, number> = {
      BREAKFAST: 0.300,
      LUNCH: 0.450,
      SNACKS: 0.200,
      DINNER: 0.450,
    };
    const avgPortion = portionWeights[params.mealType] || 0.400;
    const prepKg = Number((params.expectedStudents * avgPortion).toFixed(2));
    const plateKg = Number((prepKg * 0.07).toFixed(2));
    const surplusKg = Number((prepKg * 0.10).toFixed(2));
    const consumedKg = Number((prepKg - plateKg - surplusKg).toFixed(2));
    const totalWasteKg = Number((plateKg + surplusKg).toFixed(2));
    const wastePercentage = Number(((totalWasteKg / prepKg) * 100).toFixed(1));

    return {
      mode: 'STATISTICAL_BASELINE',
      is_trained_model: false,
      insufficient_data_notice: 'FastAPI ML microservice is initializing or offline. Displaying transparent statistical portion baseline.',
      expected_students: params.expectedStudents,
      meal_type: params.mealType,
      predicted_preparation_kg: prepKg,
      predicted_consumed_kg: consumedKg,
      predicted_plate_waste_kg: plateKg,
      predicted_surplus_kg: surplusKg,
      predicted_total_waste_kg: totalWasteKg,
      waste_percentage: wastePercentage,
      explanation: `Statistical baseline estimate: Standard nutritional serving of ${(avgPortion * 1000).toFixed(0)}g per attendee applied across ${params.expectedStudents} students.`,
      recommendation: 'Ensure attendance lists are finalized 2 hours before preparation to prevent surplus over-cooking.',
      model_metadata: {
        model_type: 'Statistical Baseline Fallback',
        historical_records_count: histories.length,
      },
    };
  }
}

export async function trainMLModel(providerProfileId: string) {
  const histories = await prisma.mealHistory.findMany({
    where: {
      providerId: providerProfileId,
      actualAttendance: { gt: 0 },
    },
    orderBy: { mealDate: 'desc' },
  });

  const payload = {
    records: histories.map((h) => ({
      mealDate: h.mealDate.toISOString().split('T')[0],
      mealType: h.mealType,
      menu: h.menu,
      expectedStudents: h.expectedAttendance,
      actualStudents: h.actualAttendance,
      preparedKg: Number(h.preparedKg),
      plateWasteKg: Number(h.plateWasteKg),
      surplusKg: Number(h.surplusKg),
      consumedKg: Number(h.consumedKg),
      notes: h.notes,
    })),
  };

  try {
    const response = await axios.post(
      `${ENV.ML_SERVICE_URL}/api/ml/train`, payload, mlServiceRequestConfig(10000)
    );
    return response.data;
  } catch (error: any) {
    return {
      success: false,
      trained: false,
      message: `Failed to contact ML training service: ${error.message}`,
    };
  }
}

export async function getMLModelInfo() {
  try {
    const response = await axios.get(
      `${ENV.ML_SERVICE_URL}/api/ml/model-info`, mlServiceRequestConfig(4000)
    );
    return response.data;
  } catch (error: any) {
    return {
      trained: false,
      service_status: 'offline',
      message: `ML service is currently offline: ${error.message}`,
    };
  }
}
