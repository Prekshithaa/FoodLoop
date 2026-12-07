import { Request, Response, NextFunction } from 'express';
import {
  createMealHistory,
  getMealHistory,
} from '../services/mealHistoryService';

export async function handleCreateMealHistory(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const record = await createMealHistory(providerProfileId, req.body);
    return res.status(201).json({
      success: true,
      message: 'Meal preparation history saved successfully',
      data: record,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleGetMealHistory(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const { mealType, menuSearch, startDate, endDate } = req.query;

    const records = await getMealHistory(providerProfileId, {
      mealType: mealType as any,
      menuSearch: menuSearch as string,
      startDate: startDate as string,
      endDate: endDate as string,
    });

    return res.status(200).json({
      success: true,
      data: records,
    });
  } catch (error) {
    next(error);
  }
}
