import { useEffect, useRef } from 'react'
import { useShop } from '../shop'
import { Button } from './ui'

/** One order comes from one restaurant, so a dish from another one starts a new cart. */
export function ReplaceCart() {
  const { cart, quick } = useShop()
  const dialog = useRef<HTMLDialogElement>(null)
  const { question, answerQuestion } = quick

  useEffect(() => {
    if (question) dialog.current?.showModal()
    else dialog.current?.close()
  }, [question])

  return (
    <dialog
      ref={dialog}
      aria-label="Start a new cart"
      className="pop m-auto w-[min(26rem,92vw)] rounded-[2rem] border border-line bg-panel p-6 text-text"
      onClose={() => question && answerQuestion(false)}
      onClick={(event) => event.target === dialog.current && dialog.current.close()}
    >
      <div className="grid gap-4">
        <h2 className="text-2xl leading-tight font-bold tracking-tight">Start a new cart?</h2>
        <p className="text-soft">
          One order comes from one restaurant. Your cart has dishes from {cart?.restaurant_name}, and they would be replaced
          {question && ` with ${question.restaurant}`}.
        </p>
        <div className="grid gap-2">
          <Button look="solid" className="!rounded-full" onClick={() => answerQuestion(true)}>
            Start a new cart
          </Button>
          <Button className="!rounded-full" onClick={() => answerQuestion(false)}>
            Keep my cart
          </Button>
        </div>
      </div>
    </dialog>
  )
}
