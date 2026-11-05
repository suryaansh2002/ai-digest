import type { PreparedArtKey } from '../src/game/itemSheets';

export type ExamplePiece = { key: PreparedArtKey; x: number; y: number; flipped?: boolean };
export type ExampleLayout = {
  key: string;
  title: string;
  wall: string;
  floor: string;
  avatar: { x: number; y: number };
  pieces: ExamplePiece[];
};

// Developer illustrations only: these themes are not saved separately per room (#7).
export const EXAMPLE_LAYOUTS: ExampleLayout[] = [
  {
    key: 'kitchen',
    title: 'Kitchen',
    wall: 'wall_mint',
    floor: 'floor_grey',
    avatar: { x: 11, y: 9 },
    pieces: [
      { key: 'kitchen_cupboard_cream', x: 1, y: 0 },
      { key: 'kitchen_cupboard_olive', x: 4, y: 0 },
      { key: 'kitchen_window_wide', x: 8, y: 1 },
      { key: 'kitchen_counter', x: 1, y: 3 },
      { key: 'kitchen_sink', x: 3, y: 3 },
      { key: 'kitchen_stove', x: 5, y: 3 },
      { key: 'counter_microwave', x: 9, y: 3 },
      { key: 'kitchen_fridge', x: 13, y: 3 },
      { key: 'dining_table_oak', x: 5, y: 7 },
      { key: 'dining_chair_cream', x: 5, y: 10 },
      { key: 'dining_chair_oak', x: 7, y: 10, flipped: true },
      { key: 'water_cooler', x: 13, y: 9 },
      { key: 'plant_monstera', x: 1, y: 9 },
    ],
  },
  {
    key: 'bedroom',
    title: 'Bedroom',
    wall: 'wall_yellow',
    floor: 'floor_default',
    avatar: { x: 6, y: 8 },
    pieces: [
      { key: 'bedroom_fairy_lights', x: 2, y: 0 },
      { key: 'bedroom_window_grey', x: 6, y: 0 },
      { key: 'mirror_oval_silver', x: 10, y: 0 },
      { key: 'bed_double_blue', x: 2, y: 3 },
      { key: 'nightstand_oak', x: 1, y: 4 },
      { key: 'bedroom_nightstand', x: 5, y: 4 },
      { key: 'wardrobe_cream', x: 11, y: 3 },
      { key: 'dressing_table_cream', x: 7, y: 3 },
      { key: 'vanity_stool', x: 8, y: 6 },
      { key: 'rug_bedroom_round', x: 4, y: 7 },
      { key: 'dresser_cream_wide', x: 10, y: 8 },
      { key: 'lamp_study_compact', x: 0, y: 8 },
      { key: 'bedroom_vase_blue', x: 14, y: 9 },
    ],
  },
  {
    key: 'bathroom',
    title: 'Bathroom',
    wall: 'wall_mint',
    floor: 'floor_teal',
    avatar: { x: 8, y: 9 },
    pieces: [
      { key: 'bathroom_curtain_blue', x: 1, y: 0 },
      { key: 'mirror_bathroom_oval', x: 5, y: 1 },
      { key: 'bathroom_towel_rail', x: 9, y: 1 },
      { key: 'basin_pedestal', x: 1, y: 4 },
      { key: 'vanity_sink_oak', x: 5, y: 3 },
      { key: 'bathroom_cabinet_tall_taupe', x: 8, y: 3 },
      { key: 'bathroom_bath', x: 10, y: 4 },
      { key: 'bathroom_mat', x: 10, y: 5 },
      { key: 'shower_enclosed', x: 1, y: 8 },
      { key: 'bathroom_toilet', x: 5, y: 8 },
    ],
  },
  {
    key: 'study',
    title: 'Study (a decorated bedroom)',
    wall: 'wall_wood',
    floor: 'floor_default',
    avatar: { x: 7, y: 9 },
    pieces: [
      { key: 'study_notice_board', x: 2, y: 1 },
      { key: 'study_book_shelf', x: 5, y: 1 },
      { key: 'art_study_blue', x: 7, y: 1 },
      { key: 'study_computer_desk', x: 2, y: 4 },
      { key: 'study_rolling_chair', x: 2, y: 7 },
      { key: 'desk_writing_oak', x: 7, y: 4 },
      { key: 'study_chair', x: 8, y: 7 },
      { key: 'bookshelf_oak_wide', x: 12, y: 3 },
      { key: 'study_filing_cabinet', x: 5, y: 3 },
      { key: 'study_printer_cabinet', x: 0, y: 8 },
      { key: 'bookshelf_oak_low', x: 10, y: 9 },
      { key: 'rug_midnight_woven', x: 5, y: 7 },
      { key: 'lamp_study_tall', x: 14, y: 9 },
    ],
  },
];
