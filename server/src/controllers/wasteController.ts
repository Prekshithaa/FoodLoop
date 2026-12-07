import { Request, Response, NextFunction } from 'express';
import {
  createWasteRecord,
  getWasteRecords,
  getWasteAnalyticsSummary,
} from '../services/wasteService';

export async function handleCreateWasteRecord(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const record = await createWasteRecord(providerProfileId, req.body);
    return res.status(201).json({
      success: true,
      message: 'Waste record saved successfully',
      data: record,
    });
  } catch (error) {
    next(error);
  }
}

export async function handleGetWasteRecords(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const { wasteType, mealType, startDate, endDate } = req.query;

    const records = await getWasteRecords(providerProfileId, {
      wasteType: wasteType as any,
      mealType: mealType as any,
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

export async function handleGetWasteAnalyticsSummary(req: Request, res: Response, next: NextFunction) {
  try {
    const providerProfileId = req.user!.profileId;
    const summary = await getWasteAnalyticsSummary(providerProfileId);
    return res.status(200).json({
      success: true,
      data: summary,
    });
  } catch (error) {
    next(error);
  }
}
