import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as catalog from '../services/catalog'
import { categories, myListing } from '../test/catalogFixtures'
import type { ListingInput, MyListing } from '../types/catalog'
import { formatListingPrice, formatPrice, fulfilmentLabel } from '../utils/format'
import { ImageUploader } from './ImageUploader'
import { ListingForm } from './ListingForm'

vi.mock('../services/catalog')
const api = vi.mocked(catalog)

function httpError(status: number, data: unknown) {
  const config = { headers: {} } as InternalAxiosRequestConfig
  return new AxiosError('fail', 'ERR', config, null, { status, data, statusText: '', headers: {}, config } as AxiosResponse)
}

beforeEach(() => {
  api.getCategories.mockResolvedValue(categories)
})

describe('formatting', () => {
  it('formats rupees and service starting prices', () => {
    expect(formatPrice('450.00')).toBe('₹450')
    expect(formatPrice('125000.50')).toBe('₹1,25,000.5')
    expect(formatListingPrice('450.00', null)).toBe('₹450')
    expect(formatListingPrice('2000.00', 'FIXED')).toBe('From ₹2,000')
    expect(formatListingPrice('2000.00', 'PER_HOUR')).toBe('From ₹2,000 / hour')
  })

  it('labels pickup differently for products and services', () => {
    expect(fulfilmentLabel('pickup', 'PRODUCT')).toBe('Pickup')
    expect(fulfilmentLabel('pickup', 'SERVICE')).toBe("At the creator's place")
    expect(fulfilmentLabel('online', 'SERVICE')).toBe('Online / remote')
  })
})

describe('ListingForm', () => {
  it('offers only product categories and options for a product, and sends product details', async () => {
    const user = userEvent.setup()
    const onSave = vi.fn<(input: ListingInput) => Promise<MyListing>>().mockResolvedValue(myListing())
    render(<ListingForm type="PRODUCT" submitLabel="Save" onSave={onSave} />)

    await screen.findByRole('option', { name: 'Crochet' })
    expect(screen.queryByRole('option', { name: 'Mehndi' })).not.toBeInTheDocument()
    expect(screen.queryByText('Online / remote')).not.toBeInTheDocument()
    expect(screen.queryByLabelText(/Years of experience/)).not.toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Category'), 'crochet')
    await user.type(screen.getByLabelText('Product name'), 'Crochet Teddy')
    await user.type(screen.getByLabelText('Description'), 'Soft teddy.')
    await user.type(screen.getByLabelText('Price (₹)'), '450')
    await user.click(screen.getByText('Pickup'))
    await user.click(screen.getByText('This product can be customised'))
    await user.type(screen.getByLabelText(/What can be customised/), 'Any colour.')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(onSave).toHaveBeenCalledWith({
      category: 'crochet',
      title: 'Crochet Teddy',
      description: 'Soft teddy.',
      price: '450',
      offers_pickup: true,
      offers_creator_delivery: false,
      offers_creator_travel: false,
      offers_courier: false,
      offers_online: false,
      product: {
        quantity: '1',
        delivery_charge: null,
        preparation_days: null,
        is_customisable: true,
        customisation_details: 'Any colour.',
      },
    })
    expect(await screen.findByText('Saved.')).toBeInTheDocument()
  })

  it('lets a creator add a category that is not listed', async () => {
    const user = userEvent.setup()
    const onSave = vi.fn<(input: ListingInput) => Promise<MyListing>>().mockResolvedValue(myListing())
    api.getCategories.mockResolvedValue([])
    api.addCategory.mockRejectedValueOnce(httpError(400, { detail: 'No', errors: { name: ['Enter a short category name.'] } }))
    api.addCategory.mockResolvedValueOnce({ name: 'Resin Art', slug: 'resin-art', kind: 'PRODUCT' })
    render(<ListingForm type="PRODUCT" submitLabel="Save" onSave={onSave} />)

    await user.selectOptions(screen.getByLabelText('Category'), screen.getByRole('option', { name: /add new/ }))
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(screen.getByText(/Add this category first/)).toBeInTheDocument()
    expect(onSave).not.toHaveBeenCalled()

    await user.type(screen.getByLabelText('New category name'), 'Resin Art')
    await user.click(screen.getByRole('button', { name: 'Add category' }))
    expect(await screen.findByText('Enter a short category name.')).toBeInTheDocument()

    await user.type(screen.getByLabelText('New category name'), '{Enter}')
    await waitFor(() => expect(screen.getByLabelText('Category')).toHaveValue('resin-art'))
    expect(api.addCategory).toHaveBeenLastCalledWith('Resin Art', 'PRODUCT')
    expect(screen.queryByLabelText('New category name')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(onSave.mock.lastCall![0].category).toBe('resin-art')
  })

  it('offers service options and sends service details', async () => {
    const user = userEvent.setup()
    const onSave = vi.fn<(input: ListingInput) => Promise<MyListing>>().mockResolvedValue(myListing())
    render(<ListingForm type="SERVICE" submitLabel="Save" onSave={onSave} />)

    await screen.findByRole('option', { name: 'Mehndi' })
    expect(screen.queryByRole('option', { name: 'Crochet' })).not.toBeInTheDocument()
    expect(screen.queryByText('Courier')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Quantity available')).not.toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Category'), 'mehndi')
    await user.type(screen.getByLabelText('Service name'), 'Bridal Mehndi')
    await user.type(screen.getByLabelText('Description'), 'Designs.')
    await user.type(screen.getByLabelText('Starting price (₹)'), '2000')
    await user.selectOptions(screen.getByLabelText('Charged'), 'PER_HOUR')
    await user.click(screen.getByText('Online / remote'))
    await user.type(screen.getByLabelText(/Years of experience/), '6')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    const sent = onSave.mock.lastCall![0]
    expect(sent).toMatchObject({
      category: 'mehndi',
      offers_online: true,
      offers_courier: false,
      service: { pricing_unit: 'PER_HOUR', experience_years: '6', travel_charge: null, expected_duration: '' },
    })
    expect(sent.product).toBeUndefined()
  })

  it('prefills when editing and shows nested API errors on the right fields', async () => {
    const onSave = vi.fn().mockRejectedValue(
      httpError(400, {
        code: 'validation_error',
        detail: 'Please correct the errors below.',
        errors: { title: ['Too long.'], product: { quantity: ['Must be 0 or more.'] }, fulfilment: ['Choose at least one option.'] },
      }),
    )
    render(<ListingForm type="PRODUCT" listing={myListing()} submitLabel="Save changes" onSave={onSave} />)

    expect(screen.getByLabelText('Product name')).toHaveValue('Crochet Teddy')
    expect(screen.getByLabelText('Quantity available')).toHaveValue(5)
    await waitFor(() => expect(screen.getByLabelText('Category')).toHaveValue('crochet'))

    await userEvent.setup().click(screen.getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByText('Too long.')).toBeInTheDocument()
    expect(screen.getByText('Must be 0 or more.')).toBeInTheDocument()
    expect(screen.getByText('Choose at least one option.')).toBeInTheDocument()
    expect(screen.getByLabelText('Product name')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByRole('alert')).toHaveTextContent('Please correct the highlighted fields.')
  })
})

describe('ImageUploader', () => {
  const image = (id: string) => ({ id, image: `http://api.test/${id}.jpg`, thumbnail: `http://api.test/${id}_t.jpg` })
  const file = (name: string, bytes = 1000, type = 'image/jpeg') => new File([new Uint8Array(bytes)], name, { type })

  it('uploads photos and reports the refreshed listing', async () => {
    const listing = myListing()
    const withPhotos = myListing({ images: [image('a'), image('b')] })
    api.uploadListingImage.mockResolvedValue(image('a'))
    api.getMyListing.mockResolvedValue(withPhotos)
    const onChange = vi.fn()
    render(<ImageUploader listing={listing} onChange={onChange} />)

    await userEvent.setup().upload(screen.getByLabelText('Add photos'), [file('one.jpg'), file('two.jpg')])

    await waitFor(() => expect(onChange).toHaveBeenCalledWith(withPhotos))
    expect(api.uploadListingImage).toHaveBeenCalledTimes(2)
    expect(api.uploadListingImage).toHaveBeenCalledWith(listing.id, expect.objectContaining({ name: 'one.jpg' }))
  })

  it('refuses oversized files and too many files before uploading', async () => {
    const user = userEvent.setup()
    const { rerender } = render(<ImageUploader listing={myListing()} onChange={vi.fn()} />)
    await user.upload(screen.getByLabelText('Add photos'), file('huge.jpg', 5 * 1024 * 1024 + 1))
    expect(await screen.findByRole('alert')).toHaveTextContent('larger than 5 MB')

    rerender(<ImageUploader listing={myListing({ images: ['a', 'b', 'c', 'd', 'e'].map(image) })} onChange={vi.fn()} />)
    await user.upload(screen.getByLabelText('Add photos'), [file('1.jpg'), file('2.jpg')])
    expect(await screen.findByRole('alert')).toHaveTextContent('You can add 1 more photo')
    expect(api.uploadListingImage).not.toHaveBeenCalled()
  })

  it('shrinks a large phone photo in the browser instead of refusing it', async () => {
    const drawImage = vi.fn()
    vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue({ width: 8000, height: 6000, close: vi.fn() }))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ fillRect: vi.fn(), drawImage } as never)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((done) => done(new Blob(['small'])))
    api.uploadListingImage.mockResolvedValue(image('a'))
    api.getMyListing.mockResolvedValue(myListing({ images: [image('a')] }))
    try {
      render(<ImageUploader listing={myListing()} onChange={vi.fn()} />)
      await userEvent.setup().upload(screen.getByLabelText('Add photos'), file('IMG_1.PNG', 9 * 1024 * 1024))
      await waitFor(() => expect(api.uploadListingImage).toHaveBeenCalled())
      const sent = api.uploadListingImage.mock.lastCall![1]
      expect([sent.name, sent.type, sent.size]).toEqual(['IMG_1.jpg', 'image/jpeg', 5])
      expect(drawImage).toHaveBeenCalledWith(expect.anything(), 0, 0, 1600, 1200)
    } finally {
      vi.unstubAllGlobals()
      vi.restoreAllMocks()
    }
  })

  it('explains a stored photo that no longer loads', () => {
    render(<ImageUploader listing={myListing({ images: [image('a')] })} onChange={vi.fn()} />)
    fireEvent.error(screen.getByAltText('Photo 1'))
    expect(screen.getByText(/This photo was lost/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Remove' })).toBeInTheDocument()
  })

  it('shows the API reason when an upload is rejected', async () => {
    api.uploadListingImage.mockRejectedValue(
      httpError(400, { code: 'invalid_image', detail: 'x', errors: { image: ["This file isn't a valid image."] } }),
    )
    api.getMyListing.mockResolvedValue(myListing())
    render(<ImageUploader listing={myListing()} onChange={vi.fn()} />)
    await userEvent.setup().upload(screen.getByLabelText('Add photos'), file('bad.jpg'))
    expect(await screen.findByRole('alert')).toHaveTextContent("This file isn't a valid image.")
  })

  it('marks the cover, reorders and removes', async () => {
    const user = userEvent.setup()
    const listing = myListing({ images: [image('a'), image('b')] })
    const reordered = myListing({ images: [image('b'), image('a')] })
    api.reorderListingImages.mockResolvedValue(reordered)
    api.deleteListingImage.mockResolvedValue()
    api.getMyListing.mockResolvedValue(myListing({ images: [image('b')] }))
    const onChange = vi.fn()
    render(<ImageUploader listing={listing} onChange={onChange} />)

    expect(screen.getByText('Cover')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Make cover' }))
    await waitFor(() => expect(api.reorderListingImages).toHaveBeenCalledWith(listing.id, ['b', 'a']))
    expect(onChange).toHaveBeenCalledWith(reordered)

    await user.click(screen.getAllByRole('button', { name: 'Remove' })[0])
    await waitFor(() => expect(api.deleteListingImage).toHaveBeenCalledWith(listing.id, 'a'))
  })

  it('is read-only when disabled', () => {
    render(<ImageUploader listing={myListing({ images: [image('a')] })} onChange={vi.fn()} disabled />)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })
})
