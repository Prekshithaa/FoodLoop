import { Request, Response, NextFunction } from 'express';
import {
  submitMealFeedback,
  getProviderFeedback,
  getStudentFeedbackHistory,
  getStudentImpact,
  getAllProviders,
} from '../services/feedbackService';

export async function handleSubmitFeedback(req: Request, res: Response, next: NextFunction) {
  try {
    const studentProfileId = req.user!.profileId;
    const feedback = await submitMealFeedback(studentProfileId, req.body);
    return res.status(201).json({
      success: true,
      message: 'Meal feedback submitted successfully',
      data: feedback,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleGetProviderFeedback(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const { mealType, dishName, startDate, endDate } = req.query;

    const result = await getProviderFeedback(providerProfileId, {
      mealType: mealType as any,
      dishName: dishName as string,
      startDate: startDate as string,
      endDate: endDate as string,
    });

    return res.status(200).json({
      success: true,
      data: result,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleGetStudentFeedbackHistory(req: Request, res: Response, next: NextFunction) {
  try {
    const studentProfileId = req.user!.profileId;
    const history = await getStudentFeedbackHistory(studentProfileId);
    return res.status(200).json({
      success: true,
      data: history,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleGetStudentImpact(req: Request, res: Response, next: NextFunction) {
  try {
    const studentProfileId = req.user!.profileId;
    const impact = await getStudentImpact(studentProfileId);
    return res.status(200).json({
      success: true,
      data: impact,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleGetAllProviders(req: Request, res: Response, next: NextFunction) {
  try {
    const providers = await getAllProviders();
    return res.status(200).json({
      success: true,
      data: providers,
    });
  } catch (error) {
    next(error);
  }
}
