import type { ComponentType } from 'react'
import * as curries from './curries'
import * as rice from './rice'
import * as snacks from './snacks'

export interface DishArt {
  /** The colour of the tile behind the dish. */
  tile: string
  Art: ComponentType
}

/** One drawing for each dish on the menu. What is drawn must match its allergens. */
export const DISHES: Record<string, DishArt> = {
  'Aloo Paratha': { tile: '#f4d58d', Art: snacks.AlooParatha },
  'Bhel Puri': { tile: '#58a39a', Art: snacks.BhelPuri },
  'Butter Chicken': { tile: '#f6cf6b', Art: curries.ButterChicken },
  'Chettinad Chicken': { tile: '#e8a33d', Art: curries.ChettinadChicken },
  'Chicken Kathi Roll': { tile: '#7db6d6', Art: snacks.KathiRoll },
  'Chilli Paneer': { tile: '#f5b8a0', Art: curries.ChilliPaneer },
  'Chocolate Brownie': { tile: '#a9d3cf', Art: snacks.Brownie },
  'Chole Bhature': { tile: '#f3a27e', Art: snacks.CholeBhature },
  'Crab Masala': { tile: '#8ecbd0', Art: curries.CrabMasala },
  Dabeli: { tile: '#f7c95f', Art: snacks.Dabeli },
  'Dal Makhani': { tile: '#ecb7a4', Art: curries.DalMakhani },
  'Egg Biryani': { tile: '#7fae8e', Art: rice.EggBiryani },
  'Egg Fried Rice': { tile: '#f7b267', Art: rice.EggFriedRice },
  'Fish Fry': { tile: '#f6d77f', Art: curries.FishFry },
  'Fruit Custard': { tile: '#f29fa5', Art: snacks.FruitCustard },
  'Grilled Chicken Bowl': { tile: '#f3c892', Art: curries.ChickenBowl },
  'Gulab Jamun': { tile: '#d98bab', Art: snacks.GulabJamun },
  'Hyderabadi Chicken Biryani': { tile: '#5f9c86', Art: rice.ChickenBiryani },
  'Idli Sambar': { tile: '#f8cf73', Art: curries.IdliSambar },
  'Jeera Rice': { tile: '#8db4d9', Art: rice.JeeraRice },
  'Kadai Paneer': { tile: '#f2c078', Art: curries.KadaiPaneer },
  'Kung Pao Chicken': { tile: '#f4d35e', Art: curries.KungPaoChicken },
  'Lemon Rice': { tile: '#f7a58b', Art: rice.LemonRice },
  'Masala Dosa': { tile: '#8fc1dc', Art: snacks.MasalaDosa },
  'Medu Vada': { tile: '#9cc8e0', Art: snacks.MeduVada },
  'Millet Khichdi': { tile: '#9dbf8a', Art: rice.Khichdi },
  'Mutton Biryani': { tile: '#e9b44c', Art: rice.MuttonBiryani },
  'Mysore Masala Dosa': { tile: '#f5cd79', Art: snacks.MysoreDosa },
  'Paneer Biryani': { tile: '#f0a58f', Art: rice.PaneerBiryani },
  'Paneer Butter Masala': { tile: '#86bfae', Art: curries.PaneerButterMasala },
  'Paneer Tikka Salad': { tile: '#e58e73', Art: curries.PaneerTikkaSalad },
  'Pani Puri': { tile: '#a6cf98', Art: snacks.PaniPuri },
  'Pav Bhaji': { tile: '#6fa8c9', Art: snacks.PavBhaji },
  'Peanut Chikki': { tile: '#e79a86', Art: snacks.Chikki },
  'Prawn Curry': { tile: '#f4c095', Art: curries.PrawnCurry },
  'Quinoa Salad': { tile: '#89b87d', Art: rice.QuinoaSalad },
  Rasmalai: { tile: '#9ac7c1', Art: snacks.Rasmalai },
  'Rava Upma': { tile: '#f3b76b', Art: rice.Upma },
  'Rogan Josh': { tile: '#efc56a', Art: curries.RoganJosh },
  'Schezwan Fried Rice': { tile: '#f3d27a', Art: rice.SchezwanRice },
  'Sprouts Chaat': { tile: '#f5d98f', Art: rice.SproutsChaat },
  'Vada Pav': { tile: '#ef8f6b', Art: snacks.VadaPav },
  'Veg Dum Biryani': { tile: '#f1c667', Art: rice.VegBiryani },
  'Veg Hakka Noodles': { tile: '#7ec0c4', Art: curries.Noodles },
  'Veg Manchurian': { tile: '#d9756a', Art: curries.Manchurian },
  'Veg Thali': { tile: '#e98a5b', Art: curries.Thali },
}

/** 'Masala Dosa (Large)' and 'Masala Dosa' look the same. */
export function findArt(dishName: string): DishArt {
  return DISHES[dishName.split(' (')[0]] ?? DISHES['Veg Thali']
}
