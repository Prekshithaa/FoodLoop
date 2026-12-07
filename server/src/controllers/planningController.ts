import { Request, Response, NextFunction } from 'express';
import { getMealPlanRecommendation } from '../services/planningService';
import { predictDemandWithML, trainMLModel, getMLModelInfo } from '../services/mlClientService';

export async function handleGetMealPlanRecommendation(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const { mealType, expectedStudents, portionSizeGrams } = req.body;

    const recommendation = await getMealPlanRecommendation(providerProfileId, {
      mealType,
      expectedStudents: Number(expectedStudents),
      portionSizeGrams: Number(portionSizeGrams || 350),
    });

    return res.status(200).json({
      success: true,
      data: recommendation,
    });
  } catch (error) {
    next(error);
  }
}

export async function handlePredictDemandML(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const { mealType, expectedStudents, dayOfWeek, dishName } = req.body;

    const prediction = await predictDemandWithML({
      providerProfileId,
      mealType,
      expectedStudents: Number(expectedStudents),
      dayOfWeek: dayOfWeek !== undefined ? Number(dayOfWeek) : undefined,
      dishName: dishName as string,
    });

    return res.status(200).json({
      success: true,
      data: prediction,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleTrainMLModel(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const result = await trainMLModel(providerProfileId);
    return res.status(200).json({
      success: true,
      data: result,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleGetMLModelInfo(req: Request, res: Response, next: NextFunction) {
  try {
    const info = await getMLModelInfo();
    return res.status(200).json({
      success: true,
      data: info,
    });
  } catch (error) {
    next(error);
  }
}
